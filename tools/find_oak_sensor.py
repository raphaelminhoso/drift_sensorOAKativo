import ipaddress
import re
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


COMMON_OAK_PORTS = (11490, 11491, 11492, 14444)
RESULT_PATH = Path(__file__).with_name("oak_scan_result.txt")
SCAN_TIMEOUT_SECONDS = 0.08


def log(lines, text=""):
    print(text)
    lines.append(text)


def run_text(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=12, shell=True)
        return (result.stdout or "") + (result.stderr or "")
    except Exception as exc:
        return f"{exc}"


def depthai_devices(lines):
    log(lines, "=== Busca pelo DepthAI ===")
    try:
        import depthai as dai
    except Exception as exc:
        log(lines, f"DepthAI nao esta instalado ou falhou ao importar: {exc}")
        return []

    try:
        devices = dai.Device.getAllAvailableDevices()
    except Exception as exc:
        log(lines, f"DepthAI falhou ao listar dispositivos: {exc}")
        return []

    found = []
    log(lines, f"Dispositivos encontrados: {len(devices)}")
    for index, device in enumerate(devices, 1):
        name = getattr(device, "name", "") or ""
        mxid = getattr(device, "mxid", "") or ""
        protocol = getattr(device, "protocol", "") or ""
        line = f"{index}. name={name} mxid={mxid} protocol={protocol}"
        log(lines, line)
        if name:
            found.append(name)
    return found


def arp_candidates(lines):
    log(lines)
    log(lines, "=== Vizinhos ARP conhecidos ===")
    output = run_text("arp -a")
    ips = sorted(set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", output)))
    for ip in ips:
        if not ip.startswith(("224.", "239.", "255.")):
            log(lines, ip)
    return ips


def local_networks(lines):
    output = run_text("ipconfig")
    ips = re.findall(r"IPv4[^:\n]*:\s*([\d.]+)", output)
    masks = re.findall(r"(?:Subnet Mask|Mascara de Sub-rede)[^:\n]*:\s*([\d.]+)", output)
    networks = []
    for ip, mask in zip(ips, masks):
        try:
            interface = ipaddress.IPv4Interface(f"{ip}/{mask}")
            network = interface.network
            if network.prefixlen >= 24:
                networks.append(network)
        except Exception:
            continue

    log(lines)
    log(lines, "=== Redes locais detectadas ===")
    for network in networks:
        log(lines, str(network))
    return networks


def port_open(ip, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(SCAN_TIMEOUT_SECONDS)
        return sock.connect_ex((str(ip), port)) == 0


def scan_one_ip(ip):
    open_ports = []
    for port in COMMON_OAK_PORTS:
        try:
            if port_open(ip, port):
                open_ports.append(port)
        except Exception:
            pass
    return str(ip), open_ports


def scan_ips(lines, ips):
    log(lines)
    log(lines, "=== Teste de portas OAK ===")
    log(lines, f"Testando {len(ips)} IPs em paralelo...")
    found = []
    with ThreadPoolExecutor(max_workers=64) as executor:
        futures = [executor.submit(scan_one_ip, ip) for ip in ips]
        for future in as_completed(futures):
            ip, open_ports = future.result()
            if open_ports:
                found.append((ip, open_ports))
                log(lines, f"{ip} portas abertas: {', '.join(map(str, open_ports))}")
    if not found:
        log(lines, "Nenhuma porta OAK comum respondeu.")
    return found


def main():
    lines = []
    found_by_depthai = depthai_devices(lines)
    arp_ips = arp_candidates(lines)
    networks = local_networks(lines)

    scan_set = {"192.168.15.223"}
    scan_set.update(arp_ips)
    for network in networks:
        hosts = list(network.hosts())
        if len(hosts) <= 254:
            scan_set.update(str(host) for host in hosts)

    scan_ips(lines, sorted(scan_set, key=lambda ip: tuple(int(part) for part in ip.split("."))))

    log(lines)
    log(lines, "=== Como usar ===")
    if found_by_depthai:
        log(lines, "O DepthAI encontrou o OAK. Rode: 3_sensor_camera_tracking.bat")
    else:
        log(lines, "Se aparecer um IP acima com portas abertas, rode:")
        log(lines, "3_sensor_camera_tracking.bat --oak-ip IP_ENCONTRADO")
    log(lines, "Se nada aparecer, confira cabo/rede/energia e permita Python no Firewall do Windows.")

    RESULT_PATH.write_text("\n".join(lines), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
