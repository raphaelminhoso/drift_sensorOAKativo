import argparse
import math
import socket
import sys
import time


def main():
    parser = argparse.ArgumentParser(description="Simula pacotes UDP do sensor para testar o jogo")
    parser.add_argument("--udp-host", default="127.0.0.1")
    parser.add_argument("--udp-port", type=int, default=5055)
    parser.add_argument("--seconds", type=float, default=20.0)
    parser.add_argument("--status", default="BODY", choices=("BODY", "HAND"))
    args = parser.parse_args()

    target = (args.udp_host, args.udp_port)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    started = time.time()
    sent = 0

    print(f"Enviando {args.status} falso para {target[0]}:{target[1]} por {args.seconds:.0f}s...")
    while time.time() - started < args.seconds:
        t = time.time() - started
        x = 0.5 + math.cos(t * 1.4) * 0.28
        y = 0.5 + math.sin(t * 1.9) * 0.22
        payload = f"{args.status},{x:.5f},{y:.5f},1.000,0,{time.time():.3f},1.200"
        sock.sendto(payload.encode("ascii"), target)
        sent += 1
        time.sleep(1.0 / 30.0)

    print(f"Pacotes enviados: {sent}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
