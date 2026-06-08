import argparse
from contextlib import nullcontext
import math
from pathlib import Path
import socket
import ssl
import sys
import time
from urllib.request import urlopen

import cv2
import depthai as dai
import numpy as np

try:
    import mediapipe as mp
except ImportError:
    print("MediaPipe nao esta instalado. Rode: python -m pip install mediapipe")
    raise


PALM_LANDMARKS = (0, 5, 9, 13, 17)
HAND_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
POSE_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
PREVIEW_TITLE = "OAK sensor camera - tracking"
MIN_MODEL_BYTES = 1_000_000
POSE_CENTER_LANDMARKS = (11, 12, 23, 24)
POSE_DRAW_LANDMARKS = (0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)


def palm_center(hand_landmarks):
    points = [hand_landmarks[i] for i in PALM_LANDMARKS]
    x = sum(p.x for p in points) / len(points)
    y = sum(p.y for p in points) / len(points)
    return x, y


def hand_area(hand_landmarks):
    xs = [p.x for p in hand_landmarks]
    ys = [p.y for p in hand_landmarks]
    return max(0.0, max(xs) - min(xs)) * max(0.0, max(ys) - min(ys))


def visible_pose_points(pose_landmarks, indexes=None, min_visibility=0.35):
    selected = indexes if indexes is not None else range(len(pose_landmarks))
    points = []
    for index in selected:
        point = pose_landmarks[index]
        visibility = getattr(point, "visibility", 1.0)
        if visibility >= min_visibility:
            points.append(point)
    return points


def body_center(pose_landmarks):
    points = visible_pose_points(pose_landmarks, POSE_CENTER_LANDMARKS, 0.25)
    if len(points) < 2:
        points = visible_pose_points(pose_landmarks, None, 0.45)
    if not points:
        return None
    x = sum(p.x for p in points) / len(points)
    y = sum(p.y for p in points) / len(points)
    return x, y


def body_area(pose_landmarks):
    points = visible_pose_points(pose_landmarks, None, 0.35)
    if not points:
        return 0.0
    xs = [p.x for p in points]
    ys = [p.y for p in points]
    return max(0.0, max(xs) - min(xs)) * max(0.0, max(ys) - min(ys))


def body_arms_open(pose_landmarks, ratio):
    needed = (11, 12, 15, 16)
    for index in needed:
        visibility = getattr(pose_landmarks[index], "visibility", 1.0)
        if visibility < 0.22:
            return False

    left_shoulder = pose_landmarks[11]
    right_shoulder = pose_landmarks[12]
    left_wrist = pose_landmarks[15]
    right_wrist = pose_landmarks[16]
    shoulder_width = math.hypot(left_shoulder.x - right_shoulder.x, left_shoulder.y - right_shoulder.y)
    wrist_width = math.hypot(left_wrist.x - right_wrist.x, left_wrist.y - right_wrist.y)
    if shoulder_width <= 0.04:
        return False

    shoulder_min_x = min(left_shoulder.x, right_shoulder.x)
    shoulder_max_x = max(left_shoulder.x, right_shoulder.x)
    wrist_min_x = min(left_wrist.x, right_wrist.x)
    wrist_max_x = max(left_wrist.x, right_wrist.x)
    outside_shoulders = wrist_min_x < shoulder_min_x - shoulder_width * 0.10 and wrist_max_x > shoulder_max_x + shoulder_width * 0.10
    shoulder_y = (left_shoulder.y + right_shoulder.y) * 0.5
    arms_not_down = max(abs(left_wrist.y - shoulder_y), abs(right_wrist.y - shoulder_y)) < max(0.48, shoulder_width * 2.15)
    return wrist_width >= shoulder_width * ratio and outside_shoulders and arms_not_down


def download_model(path, url):
    contexts = []
    try:
        import certifi
        contexts.append(("certifi", ssl.create_default_context(cafile=certifi.where())))
    except Exception:
        pass
    contexts.append(("sistema", ssl.create_default_context()))
    contexts.append(("sem verificacao SSL", ssl._create_unverified_context()))

    last_error = None
    for label, context in contexts:
        try:
            print(f"Baixando modelo MediaPipe usando certificado: {label}")
            with urlopen(url, context=context, timeout=60) as response:
                data = response.read()
            if len(data) < MIN_MODEL_BYTES:
                raise RuntimeError(f"download incompleto ({len(data)} bytes)")
            path.write_bytes(data)
            return
        except Exception as exc:
            last_error = exc
            print(f"Falhou com {label}: {exc}")

    raise RuntimeError(f"Nao foi possivel baixar o modelo MediaPipe: {last_error}")


def ensure_model(model_path, url):
    path = Path(model_path)
    if path.exists() and path.stat().st_size >= MIN_MODEL_BYTES:
        return path
    if path.exists():
        print(f"Removendo modelo incompleto em {path} ({path.stat().st_size} bytes)")
        path.unlink()

    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Baixando modelo MediaPipe em {path}...")
    download_model(path, url)
    return path


def apply_camera_controls(cam, exposure_us, iso):
    try:
        cam.initialControl.setAntiBandingMode(dai.CameraControl.AntiBandingMode.MAINS_60_HZ)
    except Exception:
        pass

    if exposure_us > 0:
        cam.initialControl.setManualExposure(exposure_us, iso)
    else:
        try:
            cam.initialControl.setAutoExposureEnable()
        except Exception:
            pass

    try:
        cam.initialControl.setAutoWhiteBalanceMode(dai.CameraControl.AutoWhiteBalanceMode.AUTO)
    except Exception:
        pass


def make_pipeline(width, height, enable_depth, exposure_us, iso):
    pipeline = dai.Pipeline()

    cam = pipeline.create(dai.node.ColorCamera)
    cam.setBoardSocket(dai.CameraBoardSocket.CAM_A)
    cam.setResolution(dai.ColorCameraProperties.SensorResolution.THE_1080_P)
    cam.setPreviewSize(width, height)
    cam.setInterleaved(False)
    cam.setColorOrder(dai.ColorCameraProperties.ColorOrder.BGR)
    cam.setFps(30)
    apply_camera_controls(cam, exposure_us, iso)

    xout = pipeline.create(dai.node.XLinkOut)
    xout.setStreamName("preview")
    cam.preview.link(xout.input)

    if enable_depth:
        mono_left = pipeline.create(dai.node.MonoCamera)
        mono_right = pipeline.create(dai.node.MonoCamera)
        stereo = pipeline.create(dai.node.StereoDepth)

        mono_left.setBoardSocket(dai.CameraBoardSocket.CAM_B)
        mono_right.setBoardSocket(dai.CameraBoardSocket.CAM_C)
        mono_left.setResolution(dai.MonoCameraProperties.SensorResolution.THE_400_P)
        mono_right.setResolution(dai.MonoCameraProperties.SensorResolution.THE_400_P)

        stereo.setDefaultProfilePreset(dai.node.StereoDepth.PresetMode.HIGH_DENSITY)
        stereo.setLeftRightCheck(True)
        stereo.setSubpixel(True)
        stereo.setDepthAlign(dai.CameraBoardSocket.CAM_A)
        try:
            stereo.setOutputSize(width, height)
        except Exception:
            pass

        mono_left.out.link(stereo.left)
        mono_right.out.link(stereo.right)

        xout_depth = pipeline.create(dai.node.XLinkOut)
        xout_depth.setStreamName("depth")
        stereo.depth.link(xout_depth.input)

    return pipeline


def resolve_device_info(oak_ip):
    if oak_ip and oak_ip.lower() != "auto":
        return dai.DeviceInfo(oak_ip), f"IP {oak_ip}"

    devices = dai.Device.getAllAvailableDevices()
    if not devices:
        return None, "auto"

    device = devices[0]
    label_parts = ["auto"]
    try:
        label_parts.append(device.getMxId())
    except Exception:
        pass
    try:
        label_parts.append(device.name)
    except Exception:
        pass
    return device, " / ".join(label_parts)


def wait_for_device_info(oak_ip, attempts=8, delay_seconds=1.0):
    last_label = "auto"
    for attempt in range(1, attempts + 1):
        device_info, device_label = resolve_device_info(oak_ip)
        last_label = device_label
        if device_info is not None:
            if attempt > 1:
                print(f"OAK encontrado na tentativa {attempt}.")
            return device_info, device_label

        print(f"OAK nao encontrado (tentativa {attempt}/{attempts}). Aguardando...")
        time.sleep(delay_seconds)

    return None, last_label


def sample_depth_meters(depth_frame, x, y, radius=8, min_mm=180, max_mm=4500):
    if depth_frame is None:
        return 0.0

    height, width = depth_frame.shape[:2]
    cx = int(max(0.0, min(1.0, x)) * (width - 1))
    cy = int(max(0.0, min(1.0, y)) * (height - 1))
    x0 = max(0, cx - radius)
    x1 = min(width, cx + radius + 1)
    y0 = max(0, cy - radius)
    y1 = min(height, cy + radius + 1)

    roi = depth_frame[y0:y1, x0:x1]
    valid = roi[(roi >= min_mm) & (roi <= max_mm)]
    if valid.size == 0:
        return 0.0
    return float(np.median(valid)) / 1000.0


def make_motion_mask(frame, previous_gray):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (9, 9), 0)
    if previous_gray is None:
        return None, gray

    diff = cv2.absdiff(gray, previous_gray)
    _, mask = cv2.threshold(diff, 18, 255, cv2.THRESH_BINARY)
    kernel = np.ones((7, 7), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_DILATE, kernel)
    return mask, gray


def depth_body_target(depth_frame, motion_mask=None, previous_center=None, locked=False, min_mm=500, max_mm=4200):
    if depth_frame is None:
        return None

    valid = depth_frame[(depth_frame >= min_mm) & (depth_frame <= max_mm)]
    if valid.size < 300:
        return None

    near_mm = float(np.percentile(valid, 18))
    cutoff_mm = min(max_mm, near_mm + (1250.0 if locked else 850.0))
    mask = ((depth_frame >= min_mm) & (depth_frame <= cutoff_mm)).astype(np.uint8) * 255
    mask = cv2.medianBlur(mask, 5)
    kernel = np.ones((9, 9), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    height, width = depth_frame.shape[:2]
    best = None
    best_score = 0.0
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < 650:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        if h < 18 or w < 12:
            continue

        aspect = h / max(1.0, float(w))
        too_horizontal = w > width * 0.34 and aspect < 0.55

        motion_ratio = 0.0
        if motion_mask is not None:
            motion_roi = motion_mask[y:y + h, x:x + w]
            motion_ratio = cv2.countNonZero(motion_roi) / max(1.0, float(w * h))

        if too_horizontal and motion_ratio < (0.015 if locked else 0.06):
            continue

        vertical_bonus = min(2.0, max(0.25, aspect))
        motion_bonus = 1.0 + motion_ratio * 10.0
        proximity_bonus = 1.0
        cx = x + w * 0.5
        cy = y + h * 0.45
        distance01 = 1.0
        if previous_center is not None:
            px = previous_center[0] * width
            py = previous_center[1] * height
            distance01 = math.hypot((cx - px) / width, (cy - py) / height)
            if locked and distance01 > 0.34:
                continue
            proximity_bonus = 1.0 + max(0.0, 1.0 - distance01 * (4.2 if locked else 2.8)) * (4.0 if locked else 1.0)

        score = area * vertical_bonus * motion_bonus * proximity_bonus
        if score > best_score:
            roi = depth_frame[y:y + h, x:x + w]
            roi_valid = roi[(roi >= min_mm) & (roi <= max_mm)]
            depth_meters = float(np.median(roi_valid)) / 1000.0 if roi_valid.size else 0.0
            best = {
                "center": (cx / max(1, width - 1), cy / max(1, height - 1)),
                "rect": (x, y, w, h),
                "area": area / float(width * height),
                "depth": depth_meters,
            }
            best_score = score
    return best


def depth_confidence(depth_meters, area_confidence):
    if depth_meters <= 0.0:
        return area_confidence * 0.45
    if depth_meters < 0.25 or depth_meters > 3.5:
        return area_confidence * 0.55
    return min(1.0, area_confidence + 0.2)


def enhance_frame(frame, brightness, contrast, gamma):
    if contrast != 1.0 or brightness != 0:
        frame = cv2.convertScaleAbs(frame, alpha=contrast, beta=brightness)

    if gamma != 1.0:
        table = ((np.arange(256, dtype=np.float32) / 255.0) ** gamma) * 255.0
        frame = cv2.LUT(frame, np.clip(table, 0, 255).astype(np.uint8))

    return frame


def send(sock, target, status, x, y, confidence, special, depth_meters=0.0):
    payload = f"{status},{x:.5f},{y:.5f},{confidence:.3f},{int(special)},{time.time():.3f},{depth_meters:.3f}"
    sock.sendto(payload.encode("ascii"), target)


def put_text(frame, text, pos, color, scale=0.65):
    cv2.putText(frame, text, pos, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(frame, text, pos, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 2, cv2.LINE_AA)


def draw_preview_hud(frame, status, target, smooth_x, smooth_y, special, depth_meters, packets_sent):
    status_color = (70, 255, 130) if status in ("HAND", "BODY") else (0, 230, 255) if status == "LOST" else (120, 120, 255)
    put_text(frame, f"sensor: {status}", (18, 30), status_color)
    put_text(frame, f"aim: {smooth_x:.2f}, {smooth_y:.2f}", (18, 58), (0, 255, 255))
    put_text(frame, f"z: {depth_meters:.2f}m" if depth_meters > 0.0 else "z: sem depth", (18, 86), (80, 220, 255), 0.6)
    put_text(frame, f"udp: {target[0]}:{target[1]} pkts:{packets_sent}", (18, 114), (210, 210, 210), 0.55)
    put_text(frame, "q ou ESC para sair", (18, frame.shape[0] - 18), (210, 210, 210), 0.55)

    if special:
        put_text(frame, "SPECIAL", (frame.shape[1] - 150, 32), (255, 0, 255), 0.75)

    px = int(smooth_x * frame.shape[1])
    py = int(smooth_y * frame.shape[0])
    cv2.circle(frame, (px, py), 18, (0, 255, 255), 3)
    cv2.line(frame, (px - 34, py), (px - 10, py), (0, 255, 255), 2)
    cv2.line(frame, (px + 10, py), (px + 34, py), (0, 255, 255), 2)
    cv2.line(frame, (px, py - 34), (px, py - 10), (0, 255, 255), 2)
    cv2.line(frame, (px, py + 10), (px, py + 34), (0, 255, 255), 2)


def main():
    parser = argparse.ArgumentParser(description="OAK hand tracker -> UDP aim controller")
    parser.add_argument("--oak-ip", default="auto", help="IP do OAK PoE ou 'auto' para detectar")
    parser.add_argument("--udp-host", default="127.0.0.1", help="Host onde o jogo esta rodando")
    parser.add_argument("--udp-port", type=int, default=5055, help="Porta UDP do jogo")
    parser.add_argument("--width", type=int, default=640, help="Largura do preview do OAK")
    parser.add_argument("--height", type=int, default=360, help="Altura do preview do OAK")
    parser.add_argument("--no-mirror", action="store_true", help="Nao espelhar o X da mira")
    parser.add_argument("--preview", action="store_true", help="Mostrar janela da camera com tracking")
    parser.add_argument("--no-depth", action="store_true", help="Desliga leitura de profundidade/Z")
    parser.add_argument("--exposure-us", type=int, default=18000, help="Exposicao manual em microssegundos; 0 usa auto")
    parser.add_argument("--iso", type=int, default=1400, help="ISO usado com --exposure-us")
    parser.add_argument("--brightness", type=int, default=30, help="Clareamento digital do frame")
    parser.add_argument("--contrast", type=float, default=1.25, help="Contraste digital do frame")
    parser.add_argument("--gamma", type=float, default=0.85, help="Gamma digital; menor que 1 clareia")
    parser.add_argument("--tracking", choices=("body", "depth", "hand"), default="body", help="Usa corpo MediaPipe, depth/Z ou mao")
    parser.add_argument("--depth-fallback", action="store_true", help="No modo body, usa depth/Z se a pose sumir")
    parser.add_argument("--special-distance", type=float, default=0.62, help="Distancia normalizada entre duas maos para especial")
    parser.add_argument("--body-special-ratio", type=float, default=1.55, help="Abertura dos pulsos vs ombros para especial no modo body")
    parser.add_argument("--max-seconds", type=float, default=0.0, help="Tempo maximo de execucao para teste; 0 roda ate fechar")
    parser.add_argument("--hand-model", default="tools/models/hand_landmarker.task", help="Caminho do modelo MediaPipe Hand Landmarker")
    parser.add_argument("--pose-model", default="tools/models/pose_landmarker_lite.task", help="Caminho do modelo MediaPipe Pose Landmarker")
    args = parser.parse_args()

    target = (args.udp_host, args.udp_port)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if args.tracking == "depth" and args.no_depth:
        print("--tracking depth precisa do depth ligado. Remova --no-depth.")
        return 1
    use_depth = not args.no_depth and (args.tracking == "depth" or args.depth_fallback)
    pipeline = make_pipeline(args.width, args.height, use_depth, args.exposure_us, args.iso)
    landmarker_factory = None
    options = None
    if args.tracking == "depth":
        pass
    elif args.tracking == "body":
        model_path = ensure_model(args.pose_model, POSE_MODEL_URL)
        base_options = mp.tasks.BaseOptions(model_asset_path=str(model_path))
        options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=base_options,
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_poses=1,
            min_pose_detection_confidence=0.35,
            min_pose_presence_confidence=0.35,
            min_tracking_confidence=0.35,
        )
        landmarker_factory = mp.tasks.vision.PoseLandmarker
    else:
        model_path = ensure_model(args.hand_model, HAND_MODEL_URL)
        base_options = mp.tasks.BaseOptions(model_asset_path=str(model_path))
        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.55,
            min_hand_presence_confidence=0.55,
            min_tracking_confidence=0.55,
        )
        landmarker_factory = mp.tasks.vision.HandLandmarker

    smooth_x = 0.5
    smooth_y = 0.5
    has_last_hand = False
    lost_sent_at = 0.0
    packets_sent = 0
    last_depth_meters = 0.0
    last_body_center = None
    last_body_seen_at = 0.0
    previous_gray = None

    device_info, device_label = wait_for_device_info(args.oak_ip)
    if device_info is None:
        print("Nenhum OAK encontrado. Confira cabo/rede, energia e permissao do firewall.")
        print("Se outra janela do sensor estiver aberta, feche ela e rode este script de novo.")
        return 1

    print(f"Conectando OAK ({device_label})...")
    with dai.Device(pipeline, device_info) as device:
        print(f"OAK conectado: {device.getMxId()} / {device.getDeviceName()}")
        if args.preview:
            print(f"Preview ligado: janela '{PREVIEW_TITLE}'. Aperte q ou ESC para sair.")
        queue = device.getOutputQueue("preview", maxSize=1, blocking=False)
        depth_queue = device.getOutputQueue("depth", maxSize=1, blocking=False) if use_depth else None
        started_at = time.time()

        tracker_context = landmarker_factory.create_from_options(options) if landmarker_factory is not None else nullcontext(None)
        with tracker_context as tracker:
            while True:
                if args.max_seconds > 0.0 and time.time() - started_at >= args.max_seconds:
                    break

                packet = queue.get()
                latest_packet = queue.tryGet()
                while latest_packet is not None:
                    packet = latest_packet
                    latest_packet = queue.tryGet()
                frame = packet.getCvFrame()
                frame = enhance_frame(frame, args.brightness, args.contrast, args.gamma)
                motion_mask, current_gray = make_motion_mask(frame, previous_gray)
                previous_gray = current_gray
                depth_frame = None
                if depth_queue is not None:
                    depth_packet = depth_queue.tryGet()
                    latest_depth_packet = depth_queue.tryGet()
                    while latest_depth_packet is not None:
                        depth_packet = latest_depth_packet
                        latest_depth_packet = depth_queue.tryGet()
                    if depth_packet is not None:
                        depth_frame = depth_packet.getFrame()
                preview_frame = cv2.flip(frame, 1) if args.preview and not args.no_mirror else (frame.copy() if args.preview else None)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                timestamp_ms = int((time.time() - started_at) * 1000)
                result = tracker.detect_for_video(mp_image, timestamp_ms) if tracker is not None else None

                target_centers = []
                best_target = None
                best_center = None
                best_depth_override = 0.0
                best_area = -1.0
                status_name = "HAND" if args.tracking == "hand" else "BODY"
                frame_status = "WAITING" if not has_last_hand else "LOST"
                frame_special = False

                if args.tracking == "depth":
                    locked = last_body_center is not None and (time.time() - last_body_seen_at) < 4.0
                    depth_target = depth_body_target(depth_frame, motion_mask, last_body_center, locked)
                    if depth_target is not None:
                        best_center = depth_target["center"]
                        best_area = max(best_area, depth_target["area"])
                        best_depth_override = depth_target["depth"]
                        if args.preview:
                            x, y, w, h = depth_target["rect"]
                            draw_x = preview_frame.shape[1] - x - w if not args.no_mirror else x
                            cv2.rectangle(preview_frame, (int(draw_x), int(y)), (int(draw_x + w), int(y + h)), (80, 255, 255), 2)

                elif args.tracking == "body" and result.pose_landmarks:
                    for pose_landmarks in result.pose_landmarks:
                        center = body_center(pose_landmarks)
                        if center is None:
                            continue
                        cx, cy = center
                        area = body_area(pose_landmarks)
                        target_centers.append((cx, cy))
                        if area > best_area:
                            best_area = area
                            best_target = pose_landmarks
                            best_center = (cx, cy)

                        if args.preview:
                            for point in visible_pose_points(pose_landmarks, POSE_DRAW_LANDMARKS, 0.25):
                                draw_x = 1.0 - point.x if not args.no_mirror else point.x
                                cv2.circle(preview_frame, (int(draw_x * preview_frame.shape[1]), int(point.y * preview_frame.shape[0])), 4, (80, 255, 120), -1)

                elif args.tracking == "hand" and result.hand_landmarks:
                    for hand_landmarks in result.hand_landmarks:
                        cx, cy = palm_center(hand_landmarks)
                        area = hand_area(hand_landmarks)
                        target_centers.append((cx, cy))
                        if area > best_area:
                            best_area = area
                            best_target = hand_landmarks
                            best_center = (cx, cy)

                        if args.preview:
                            for point in hand_landmarks:
                                draw_x = 1.0 - point.x if not args.no_mirror else point.x
                                cv2.circle(preview_frame, (int(draw_x * preview_frame.shape[1]), int(point.y * preview_frame.shape[0])), 2, (0, 200, 255), -1)

                if args.tracking == "body" and best_center is None:
                    locked = last_body_center is not None and (time.time() - last_body_seen_at) < 4.0
                    depth_target = depth_body_target(depth_frame, motion_mask, last_body_center, locked)
                    if depth_target is not None:
                        best_center = depth_target["center"]
                        best_area = max(best_area, depth_target["area"])
                        best_depth_override = depth_target["depth"]
                        if args.preview:
                            x, y, w, h = depth_target["rect"]
                            draw_x = preview_frame.shape[1] - x - w if not args.no_mirror else x
                            cv2.rectangle(preview_frame, (int(draw_x), int(y)), (int(draw_x + w), int(y + h)), (80, 255, 255), 2)

                if best_center is not None:
                    sensor_x, sensor_y = best_center
                    last_body_center = best_center
                    last_body_seen_at = time.time()
                    raw_x, raw_y = sensor_x, sensor_y
                    depth_meters = best_depth_override if best_depth_override > 0.0 else sample_depth_meters(depth_frame, sensor_x, sensor_y)
                    if depth_meters > 0.0:
                        last_depth_meters = depth_meters
                    if not args.no_mirror:
                        raw_x = 1.0 - raw_x

                    alpha = 0.92 if has_last_hand else 1.0
                    smooth_x = smooth_x + (raw_x - smooth_x) * alpha
                    smooth_y = smooth_y + (raw_y - smooth_y) * alpha
                    smooth_x = max(0.0, min(1.0, smooth_x))
                    smooth_y = max(0.0, min(1.0, smooth_y))
                    has_last_hand = True

                    special = False
                    if args.tracking == "body" and best_target is not None:
                        special = body_arms_open(best_target, args.body_special_ratio)
                    if args.tracking == "hand" and len(target_centers) >= 2:
                        ax, ay = target_centers[0]
                        bx, by = target_centers[1]
                        if not args.no_mirror:
                            ax = 1.0 - ax
                            bx = 1.0 - bx
                        special = math.hypot(ax - bx, ay - by) >= args.special_distance

                    area_confidence = min(1.0, best_area * (3.2 if args.tracking == "body" else 12.0))
                    confidence = depth_confidence(depth_meters, area_confidence)
                    send(sock, target, status_name, smooth_x, smooth_y, confidence, special, depth_meters)
                    packets_sent += 1
                    frame_status = status_name
                    frame_special = special

                    if args.preview:
                        px = int(raw_x * preview_frame.shape[1])
                        py = int(raw_y * preview_frame.shape[0])
                        cv2.circle(preview_frame, (px, py), 8, (255, 255, 255), 2)
                elif has_last_hand and time.time() - lost_sent_at > 0.08:
                    # LOST mantem a ultima posicao no jogo para ajudar o player quando a mao some.
                    send(sock, target, "LOST", smooth_x, smooth_y, 0.0, False, last_depth_meters)
                    packets_sent += 1
                    lost_sent_at = time.time()
                    frame_status = "LOST"

                if args.preview:
                    draw_preview_hud(preview_frame, frame_status, target, smooth_x, smooth_y, frame_special, last_depth_meters, packets_sent)
                    cv2.imshow(PREVIEW_TITLE, preview_frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (27, ord("q")):
                        break

    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
