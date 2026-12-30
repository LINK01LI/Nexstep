"""Verify the packaged Windows executable embeds the exact Nexstep ICO resource."""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
from pathlib import Path

RT_ICON = 3
RT_GROUP_ICON = 14
LOAD_LIBRARY_AS_DATAFILE = 0x00000002


def embedded_icons(executable: Path) -> dict[int, bytes]:
    """Read only RT_ICON resources from the requested build artifact."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    kernel32.LoadLibraryExW.restype = wintypes.HMODULE
    kernel32.FindResourceW.argtypes = [wintypes.HMODULE, wintypes.LPCVOID, wintypes.LPCVOID]
    kernel32.FindResourceW.restype = wintypes.HRSRC
    kernel32.LoadResource.argtypes = [wintypes.HMODULE, wintypes.HRSRC]
    kernel32.LoadResource.restype = wintypes.HGLOBAL
    kernel32.LockResource.argtypes = [wintypes.HGLOBAL]
    kernel32.LockResource.restype = wintypes.LPVOID
    kernel32.SizeofResource.argtypes = [wintypes.HMODULE, wintypes.HRSRC]
    kernel32.SizeofResource.restype = wintypes.DWORD
    kernel32.FreeLibrary.argtypes = [wintypes.HMODULE]
    library = kernel32.LoadLibraryExW(str(executable.resolve()), None, LOAD_LIBRARY_AS_DATAFILE)
    if not library:
        raise ctypes.WinError(ctypes.get_last_error())
    found: dict[int, bytes] = {}
    try:
        for icon_id in range(1, 257):
            resource = kernel32.FindResourceW(library, icon_id, RT_GROUP_ICON)
            if resource:
                size = kernel32.SizeofResource(library, resource)
                data = kernel32.LockResource(kernel32.LoadResource(library, resource))
                group = ctypes.string_at(data, size)
                count = int.from_bytes(group[4:6], "little")
                if count < 1 or len(group) != 6 + 14 * count:
                    raise RuntimeError("Invalid embedded Windows group icon")
                for index in range(count):
                    offset = 6 + 14 * index
                    image_id = int.from_bytes(group[offset + 12:offset + 14], "little")
                    image_resource = kernel32.FindResourceW(library, image_id, RT_ICON)
                    if not image_resource:
                        raise RuntimeError(f"Missing RT_ICON resource {image_id}")
                    image_size = kernel32.SizeofResource(library, image_resource)
                    image_data = kernel32.LockResource(kernel32.LoadResource(library, image_resource))
                    found[image_id] = ctypes.string_at(image_data, image_size)
                if found:
                    return found
    finally:
        kernel32.FreeLibrary(library)
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("expected_icon", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    icons = embedded_icons(args.executable)
    if not icons:
        raise RuntimeError(f"No embedded Windows icon group found in {args.executable}")
    expected = args.expected_icon.read_bytes()
    if expected[:4] != b"\x00\x00\x01\x00":
        raise RuntimeError("Brand icon is not an ICO file")
    expected_count = int.from_bytes(expected[4:6], "little")
    for index in range(expected_count):
        offset = 6 + 16 * index
        entry = expected[offset:offset + 16]
        image_size = int.from_bytes(entry[8:12], "little")
        image_offset = int.from_bytes(entry[12:16], "little")
        payload = expected[image_offset:image_offset + image_size]
        if payload not in icons.values():
            raise RuntimeError(f"Packaged EXE does not contain brand ICO image {index + 1}/{expected_count}")
    args.output.write_bytes(expected)
    print(f"Verified exact Nexstep ICO resource in {args.executable.name}: {len(icons)} images")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
