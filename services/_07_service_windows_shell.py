"""Escritorio de Windows: identidad de la app, ícono y acceso en el menú Inicio.

INOBS corre con el ``pythonw.exe`` de su entorno virtual. Si ese Python es el de la Tienda
(una app empaquetada), la ventana pertenece al paquete de Python: la barra de tareas la
agrupa con Python y le pone su ícono. La identidad del paquete pesa más que
``set_app_id`` (el AppUserModelID del proceso, que basta con un Python normal): con el de
la Tienda hace falta ponerlo en la propia ventana con ``set_window_app_id`` (medido en
Windows 11 con UI Automation sobre la barra de tareas). El acceso del menú Inicio lleva el
mismo ID, así Windows une la ventana con el acceso: nombre e ícono de INOBS, y se puede
anclar.

El acceso se escribe con PowerShell, en un proceso aparte, porque el Python de la Tienda
redirige lo que escribe en AppData (donde vive el menú Inicio) a la carpeta privada de su
paquete. Por eso el ícono va dentro de la carpeta del proyecto y no en AppData.
"""

from __future__ import annotations

import base64
import ctypes
import os
import struct
import subprocess
import sys
import uuid
from pathlib import Path

APP_ID = "TheShimmyXD.INOBS"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SHORTCUT_TIMEOUT_S = 60

IID_PROPERTY_STORE = uuid.UUID("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")
# PKEY_AppUserModel_ID: formato y número de la propiedad System.AppUserModel.ID.
APP_ID_FORMAT = uuid.UUID("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3")
APP_ID_PROPERTY = 5
VT_EMPTY, VT_LPWSTR = 0, 31
# Posiciones en la vtable de IPropertyStore (después de las 3 de IUnknown).
RELEASE, SET_VALUE, COMMIT = 2, 6, 7


class _PropertyKey(ctypes.Structure):
    _fields_ = [("fmtid", ctypes.c_ubyte * 16), ("pid", ctypes.c_ulong)]


class _PropVariant(ctypes.Structure):
    _fields_ = [
        ("vt", ctypes.c_ushort),
        ("reserved1", ctypes.c_ushort),
        ("reserved2", ctypes.c_ushort),
        ("reserved3", ctypes.c_ushort),
        ("value", ctypes.c_void_p),
        ("extra", ctypes.c_void_p),
    ]


# Crea el .lnk con IShellLink y le pone System.AppUserModel.ID con IPropertyStore
# (WScript.Shell no sabe escribir esa propiedad). Lee todo de variables de entorno para no
# pelear con comillas. C# 5: es lo que compila el Add-Type de Windows PowerShell 5.1.
SHORTCUT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Text;

namespace InobsShell {
    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"),
     InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int c, IntPtr d, int g);
        void GetIDList(out IntPtr p);
        void SetIDList(IntPtr p);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetHotkey(out short k);
        void SetHotkey(short k);
        void GetShowCmd(out int c);
        void SetShowCmd(int c);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c, out int i);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, int r);
        void Resolve(IntPtr h, int f);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
    }

    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct PropertyKey { public Guid FormatId; public uint PropertyId; }

    [StructLayout(LayoutKind.Sequential)]
    struct PropVariant {
        public ushort VarType; public ushort R1; public ushort R2; public ushort R3;
        public IntPtr Value; public IntPtr Extra;
    }

    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"),
     InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint c);
        void GetAt(uint i, out PropertyKey k);
        void GetValue(ref PropertyKey k, out PropVariant v);
        void SetValue(ref PropertyKey k, ref PropVariant v);
        void Commit();
    }

    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    class ShellLink { }

    public static class Shortcut {
        public static void Save(string path, string target, string args, string dir,
                                string icon, string description, string appId) {
            IShellLinkW link = (IShellLinkW)new ShellLink();
            link.SetPath(target);
            link.SetArguments(args);
            link.SetWorkingDirectory(dir);
            link.SetIconLocation(icon, 0);
            link.SetDescription(description);
            PropertyKey key = new PropertyKey();
            key.FormatId = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");
            key.PropertyId = 5;  // System.AppUserModel.ID
            PropVariant value = new PropVariant();
            value.VarType = 31;  // VT_LPWSTR
            value.Value = Marshal.StringToCoTaskMemUni(appId);
            try {
                IPropertyStore store = (IPropertyStore)link;
                store.SetValue(ref key, ref value);
                store.Commit();
            } finally {
                Marshal.FreeCoTaskMem(value.Value);
            }
            ((IPersistFile)link).Save(path, true);
        }
    }
}
'@
$link = Join-Path ([Environment]::GetFolderPath('Programs')) ($env:INOBS_LINK_NAME + '.lnk')
[InobsShell.Shortcut]::Save($link, $env:INOBS_LINK_TARGET, $env:INOBS_LINK_ARGS,
    $env:INOBS_LINK_DIR, $env:INOBS_LINK_ICON, $env:INOBS_LINK_DESC, $env:INOBS_LINK_APPID)
Write-Output $link
"""


def set_app_id(app_id: str = APP_ID) -> bool:
    """Da a este proceso su AppUserModelID (antes de abrir ventanas). False fuera de Windows."""
    if sys.platform != "win32":
        return False
    return ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id) == 0


def set_window_app_id(hwnd: int, app_id: str | None = APP_ID) -> bool:
    """
    Pone (o con ``None`` quita) el AppUserModelID de una ventana. False fuera de Windows.

    Windows pide quitarlo antes de destruir la ventana; ``run_app`` lo hace al salir.
    """
    if sys.platform != "win32":
        return False
    from ctypes import wintypes

    iid = (ctypes.c_ubyte * 16).from_buffer_copy(IID_PROPERTY_STORE.bytes_le)
    store = ctypes.c_void_p()
    shell32 = ctypes.windll.shell32
    shell32.SHGetPropertyStoreForWindow.argtypes = [
        wintypes.HWND, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
    ]  # fmt: skip
    if shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(iid), ctypes.byref(store)) != 0:
        return False
    vtable = ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    call = ctypes.WINFUNCTYPE
    set_value = call(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_PropertyKey), ctypes.POINTER(_PropVariant)
    )(vtable[SET_VALUE])
    commit = call(ctypes.c_long, ctypes.c_void_p)(vtable[COMMIT])
    release = call(ctypes.c_ulong, ctypes.c_void_p)(vtable[RELEASE])
    key = _PropertyKey(
        (ctypes.c_ubyte * 16).from_buffer_copy(APP_ID_FORMAT.bytes_le), APP_ID_PROPERTY
    )
    text = ctypes.create_unicode_buffer(app_id or "")  # el almacén copia el texto
    value = _PropVariant(VT_LPWSTR if app_id else VT_EMPTY)
    if app_id:
        value.value = ctypes.cast(text, ctypes.c_void_p)
    try:
        ok = set_value(store, ctypes.byref(key), ctypes.byref(value)) == 0
        return ok and commit(store) == 0
    finally:
        release(store)


def ico_bytes(images: list[tuple[int, bytes]]) -> bytes:
    """Archivo .ico con una imagen PNG por tamaño: ``images`` es [(lado en px, PNG), ...]."""
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    entries, blobs = b"", b""
    for size, png in images:
        if not 1 <= size <= 256:
            raise ValueError(f"Un ícono mide de 1 a 256 px, no {size}.")
        side = 0 if size == 256 else size  # 0 significa 256 en el formato ICO
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset)
        blobs += png
        offset += len(png)
    return header + entries + blobs


def shortcut_env(
    name: str, target: Path, arguments: str, workdir: Path, icon: Path, description: str,
    app_id: str = APP_ID,
) -> dict[str, str]:  # fmt: skip
    """Variables que lee ``SHORTCUT_SCRIPT``."""
    return {
        "INOBS_LINK_NAME": name,
        "INOBS_LINK_TARGET": str(target),
        "INOBS_LINK_ARGS": arguments,
        "INOBS_LINK_DIR": str(workdir),
        "INOBS_LINK_ICON": str(icon),
        "INOBS_LINK_DESC": description,
        "INOBS_LINK_APPID": app_id,
    }


def create_start_menu_shortcut(
    name: str, target: Path, arguments: str, workdir: Path, icon: Path, description: str,
    app_id: str = APP_ID,
) -> Path:  # fmt: skip
    """Crea (o reemplaza) el acceso del usuario en el menú Inicio y devuelve su ruta."""
    encoded = base64.b64encode(SHORTCUT_SCRIPT.encode("utf-16-le")).decode("ascii")
    env = {
        **os.environ,
        **shortcut_env(name, target, arguments, workdir, icon, description, app_id),
    }
    done = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True, text=True, env=env, timeout=SHORTCUT_TIMEOUT_S,
        creationflags=NO_WINDOW,
    )  # fmt: skip
    if done.returncode != 0:
        raise RuntimeError(f"No se pudo crear el acceso: {done.stderr.strip()[-500:]}")
    return Path(done.stdout.strip().splitlines()[-1])
