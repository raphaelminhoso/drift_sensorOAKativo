import platform
import sys
import traceback
from pathlib import Path


LOG_PATH = Path(__file__).with_name("oak_diagnostic_result.txt")
DEFAULT_OAK_IP = "192.168.15.223"


def log(lines, text=""):
    print(text)
    lines.append(text)


def main():
    lines = []
    ok = True

    log(lines, "=== Python ===")
    log(lines, sys.executable)
    log(lines, platform.python_version())
    log(lines)

    log(lines, "=== Imports ===")
    try:
        import cv2
        log(lines, f"opencv ok: {cv2.__version__}")
    except Exception:
        ok = False
        log(lines, "opencv falhou:")
        log(lines, traceback.format_exc())

    try:
        import depthai as dai
        log(lines, f"depthai ok: {getattr(dai, '__version__', 'sem versao')}")
    except Exception:
        ok = False
        log(lines, "depthai falhou:")
        log(lines, traceback.format_exc())
        LOG_PATH.write_text("\n".join(lines), encoding="utf-8")
        return 1

    try:
        import mediapipe as mp
        log(lines, f"mediapipe ok: {getattr(mp, '__version__', 'sem versao')}")
        if not hasattr(mp, "tasks"):
            ok = False
            log(lines, "mediapipe importou, mas nao tem mp.tasks. Reinstale/atualize o mediapipe.")
    except Exception:
        ok = False
        log(lines, "mediapipe falhou:")
        log(lines, traceback.format_exc())

    log(lines)
    log(lines, "=== DepthAI dispositivos ===")
    try:
        devices = dai.Device.getAllAvailableDevices()
        log(lines, f"encontrados: {len(devices)}")
        for index, device in enumerate(devices, 1):
            log(lines, f"{index}. name={getattr(device, 'name', '')} mxid={getattr(device, 'mxid', '')} protocol={getattr(device, 'protocol', '')}")
    except Exception:
        ok = False
        log(lines, traceback.format_exc())

    log(lines)
    log(lines, f"=== Teste de frame no OAK {DEFAULT_OAK_IP} ===")
    try:
        pipeline = dai.Pipeline()
        cam = pipeline.create(dai.node.ColorCamera)
        cam.setBoardSocket(dai.CameraBoardSocket.CAM_A)
        cam.setResolution(dai.ColorCameraProperties.SensorResolution.THE_1080_P)
        cam.setPreviewSize(640, 360)
        cam.setInterleaved(False)
        cam.setColorOrder(dai.ColorCameraProperties.ColorOrder.BGR)

        xout = pipeline.create(dai.node.XLinkOut)
        xout.setStreamName("preview")
        cam.preview.link(xout.input)

        with dai.Device(pipeline, dai.DeviceInfo(DEFAULT_OAK_IP)) as device:
            log(lines, f"conectado: {device.getMxId()} / {device.getDeviceName()}")
            queue = device.getOutputQueue("preview", maxSize=1, blocking=True)
            packet = queue.get()
            frame = packet.getCvFrame()
            log(lines, f"frame ok: {frame.shape}")
    except Exception:
        ok = False
        log(lines, traceback.format_exc())

    log(lines)
    log(lines, "=== Resultado ===")
    log(lines, "OK" if ok else "ERRO - envie este arquivo para o Cursor")

    LOG_PATH.write_text("\n".join(lines), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
