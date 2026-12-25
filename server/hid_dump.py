"""Vuelca reportes HID crudos de la FLX10 para mapear jogs/crossfader/Color FX.

Uso:
    python hid_dump.py          # lee y muestra reportes (mueve controles para verlos)
    python hid_dump.py --list   # solo lista las interfaces HID de la FLX10
"""
import hid
import sys
import time

VID = 0x2B73  # AlphaTheta / Pioneer DJ
PID = 0x0041  # DDJ-FLX10


def main():
    devs = hid.enumerate(VID, PID)
    if not devs:
        print("[hid] no se encontró la FLX10 (VID 0x2B73 PID 0x0041)")
        return

    print("== Interfaces HID de la FLX10 ==")
    for i, d in enumerate(devs):
        print(f"[{i}] interface={d.get('interface_number')} "
              f"usage_page={hex(d.get('usage_page', 0))} usage={hex(d.get('usage', 0))} "
              f"serial={d.get('serial_number')}")

    if '--list' in sys.argv:
        return

    # preferir la interfaz "vendor-defined" (jogs/controles)
    target = None
    for d in devs:
        if d.get('usage_page') in (0xFF00, 0xFF60) or d.get('interface_number') in (4, 5):
            target = d
            break
    if target is None:
        target = devs[0]

    print(f"\nAbriendo interface={target.get('interface_number')} ...")
    dev = hid.device()
    try:
        dev.open_path(target['path'])
    except Exception as e:
        print(f"no se pudo abrir: {e}")
        return
    dev.set_nonblocking(True)

    print("Leyendo reportes… mueve jogs, crossfader o Color FX. Ctrl+C para salir.\n")
    prev = None
    try:
        while True:
            try:
                data = dev.read(64)
            except Exception:
                data = b''
            if data and data != prev:
                prev = data
                print(time.strftime('%H:%M:%S'), ' '.join(f'{b:02x}' for b in data))
            time.sleep(0.005)
    except KeyboardInterrupt:
        pass
    finally:
        dev.close()


if __name__ == '__main__':
    main()
