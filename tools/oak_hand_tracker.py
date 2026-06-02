import argparse
import math
from pathlib import Path
import socket
import sys
import time
from urllib.request import urlretrieve

import cv2
import depthai as dai

try:
    import mediapipe as mp
except ImportError:
    print("MediaPipe nao esta instalado. Rode: python -m pip install mediapipe")
    raise


PALM_LANDMARKS = (0, 5, 9, 13, 17)
HAND_MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"


def palm_center(hand_landmarks):
    points = [hand_landmarks[i] for i in PALM_LANDMARKS]
    x = sum(p.x for p in points) / len(points)
    y = sum(p.y for p in points) / len(points)
    return x, y


def hand_area(hand_landmarks):
    xs = [p.x for p in hand_landmarks]
    ys = [p.y for p in hand_landmarks]
    return max(0.0, max(xs) - min(xs)) * max(0.0, max(ys) - min(ys))


def ensure_hand_model(model_path):
    path = Path(model_path)
    if path.exists():
        return path

    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Baixando modelo MediaPipe em {path}...")
    urlretrieve(HAND_MODEL_URL, path)
    return path


def make_pipeline(width, height):
    pipeline = dai.Pipeline()

    cam = pipeline.create(dai.node.ColorCamera)
    cam.setBoardSocket(dai.CameraBoardSocket.CAM_A)
    cam.setResolution(dai.ColorCameraProperties.SensorResolution.THE_1080_P)
    cam.setPreviewSize(width, height)
    cam.setInterleaved(False)
    cam.setColorOrder(dai.ColorCameraProperties.ColorOrder.BGR)
    cam.setFps(30)

    xout = pipeline.create(dai.node.XLinkOut)
    xout.setStreamName("preview")
    cam.preview.link(xout.input)
    return pipeline


def send(sock, target, status, x, y, confidence, special):
    payload = f"{status},{x:.5f},{y:.5f},{confidence:.3f},{int(special)},{time.time():.3f}"
    sock.sendto(payload.encode("ascii"), target)


def main():
    parser = argparse.ArgumentParser(description="OAK hand tracker -> UDP aim controller")
    parser.add_argument("--oak-ip", default="192.168.15.223", help="IP do OAK PoE")
    parser.add_argument("--udp-host", default="127.0.0.1", help="Host onde o jogo esta rodando")
    parser.add_argument("--udp-port", type=int, default=5055, help="Porta UDP do jogo")
    parser.add_argument("--width", type=int, default=640, help="Largura do preview do OAK")
    parser.add_argument("--height", type=int, default=360, help="Altura do preview do OAK")
    parser.add_argument("--no-mirror", action="store_true", help="Nao espelhar o X da mira")
    parser.add_argument("--preview", action="store_true", help="Mostrar janela de debug")
    parser.add_argument("--special-distance", type=float, default=0.62, help="Distancia normalizada entre duas maos para especial")
    parser.add_argument("--max-seconds", type=float, default=0.0, help="Tempo maximo de execucao para teste; 0 roda ate fechar")
    parser.add_argument("--model", default="tools/models/hand_landmarker.task", help="Caminho do modelo MediaPipe Hand Landmarker")
    args = parser.parse_args()

    target = (args.udp_host, args.udp_port)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    pipeline = make_pipeline(args.width, args.height)
    model_path = ensure_hand_model(args.model)
    base_options = mp.tasks.BaseOptions(model_asset_path=str(model_path))
    options = mp.tasks.vision.HandLandmarkerOptions(
        base_options=base_options,
        running_mode=mp.tasks.vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=0.55,
        min_hand_presence_confidence=0.55,
        min_tracking_confidence=0.55,
    )

    smooth_x = 0.5
    smooth_y = 0.5
    has_last_hand = False
    lost_sent_at = 0.0

    print(f"Conectando OAK em {args.oak_ip}...")
    with dai.Device(pipeline, dai.DeviceInfo(args.oak_ip)) as device:
        print(f"OAK conectado: {device.getMxId()} / {device.getDeviceName()}")
        queue = device.getOutputQueue("preview", maxSize=4, blocking=False)
        started_at = time.time()

        with mp.tasks.vision.HandLandmarker.create_from_options(options) as hands:
            while True:
                if args.max_seconds > 0.0 and time.time() - started_at >= args.max_seconds:
                    break

                packet = queue.get()
                frame = packet.getCvFrame()
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                timestamp_ms = int((time.time() - started_at) * 1000)
                result = hands.detect_for_video(mp_image, timestamp_ms)

                hand_centers = []
                best_hand = None
                best_area = -1.0

                if result.hand_landmarks:
                    for hand_landmarks in result.hand_landmarks:
                        cx, cy = palm_center(hand_landmarks)
                        area = hand_area(hand_landmarks)
                        hand_centers.append((cx, cy))
                        if area > best_area:
                            best_area = area
                            best_hand = hand_landmarks

                        if args.preview:
                            for point in hand_landmarks:
                                cv2.circle(frame, (int(point.x * frame.shape[1]), int(point.y * frame.shape[0])), 2, (0, 200, 255), -1)

                if best_hand is not None:
                    raw_x, raw_y = palm_center(best_hand)
                    if not args.no_mirror:
                        raw_x = 1.0 - raw_x

                    alpha = 0.42 if has_last_hand else 1.0
                    smooth_x = smooth_x + (raw_x - smooth_x) * alpha
                    smooth_y = smooth_y + (raw_y - smooth_y) * alpha
                    smooth_x = max(0.0, min(1.0, smooth_x))
                    smooth_y = max(0.0, min(1.0, smooth_y))
                    has_last_hand = True

                    special = False
                    if len(hand_centers) >= 2:
                        ax, ay = hand_centers[0]
                        bx, by = hand_centers[1]
                        if not args.no_mirror:
                            ax = 1.0 - ax
                            bx = 1.0 - bx
                        special = math.hypot(ax - bx, ay - by) >= args.special_distance

                    send(sock, target, "HAND", smooth_x, smooth_y, min(1.0, best_area * 12.0), special)

                    if args.preview:
                        px = int(raw_x * frame.shape[1])
                        py = int(raw_y * frame.shape[0])
                        cv2.circle(frame, (px, py), 14, (0, 255, 255), 3)
                        cv2.putText(frame, f"aim {smooth_x:.2f},{smooth_y:.2f}", (18, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
                        if special:
                            cv2.putText(frame, "SPECIAL", (18, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 0, 255), 2)
                elif has_last_hand and time.time() - lost_sent_at > 0.08:
                    # LOST mantem a ultima posicao no jogo para ajudar o player quando a mao some.
                    send(sock, target, "LOST", smooth_x, smooth_y, 0.0, False)
                    lost_sent_at = time.time()

                if args.preview:
                    cv2.imshow("OAK hand tracker", frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key in (27, ord("q")):
                        break

    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
