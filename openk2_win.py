"""Backend Windows do openk2: acha o K2 e envia Feature Reports pelo hid.dll (ctypes, sem dependencias).

E o mesmo caminho que o app oficial usa (hiddll.dll): SetupAPI para listar as interfaces HID,
HidP_GetCaps para achar as duas colecoes vendor-defined (0xFF01 = comando, 0xFF00 = dados) e
HidD_SetFeature para enviar. No Windows cada colecao HID vira uma interface (um "path") separada.
Nao precisa de driver nem de permissao especial: colecoes vendor-defined nao sao bloqueadas pelo sistema.
"""

import ctypes
from ctypes import wintypes

_hid = ctypes.WinDLL("hid", use_last_error=True)
_setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

DIGCF_PRESENT, DIGCF_DEVICEINTERFACE = 0x02, 0x10
GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
FILE_SHARE_READ, FILE_SHARE_WRITE = 0x01, 0x02
OPEN_EXISTING = 3
ERROR_ACCESS_DENIED = 5
HIDP_STATUS_SUCCESS = 0x00110000
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wintypes.DWORD),
                ("Reserved", ctypes.c_size_t)]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Size", wintypes.ULONG), ("VendorID", wintypes.USHORT), ("ProductID", wintypes.USHORT),
                ("VersionNumber", wintypes.USHORT)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = ([("Usage", wintypes.USHORT), ("UsagePage", wintypes.USHORT),
                 ("InputReportByteLength", wintypes.USHORT), ("OutputReportByteLength", wintypes.USHORT),
                 ("FeatureReportByteLength", wintypes.USHORT), ("Reserved", wintypes.USHORT * 17)] +
                [(n, wintypes.USHORT) for n in (
                    "NumberLinkCollectionNodes", "NumberInputButtonCaps", "NumberInputValueCaps",
                    "NumberInputDataIndices", "NumberOutputButtonCaps", "NumberOutputValueCaps",
                    "NumberOutputDataIndices", "NumberFeatureButtonCaps", "NumberFeatureValueCaps",
                    "NumberFeatureDataIndices")])


def _proto(fn, restype, *argtypes):
    fn.restype = restype
    fn.argtypes = argtypes
    return fn


_P = ctypes.POINTER
HidD_GetHidGuid = _proto(_hid.HidD_GetHidGuid, None, _P(GUID))
HidD_GetAttributes = _proto(_hid.HidD_GetAttributes, wintypes.BOOLEAN, wintypes.HANDLE, _P(HIDD_ATTRIBUTES))
HidD_GetPreparsedData = _proto(_hid.HidD_GetPreparsedData, wintypes.BOOLEAN, wintypes.HANDLE,
                               _P(ctypes.c_void_p))
HidD_FreePreparsedData = _proto(_hid.HidD_FreePreparsedData, wintypes.BOOLEAN, ctypes.c_void_p)
HidP_GetCaps = _proto(_hid.HidP_GetCaps, wintypes.LONG, ctypes.c_void_p, _P(HIDP_CAPS))
HidD_SetFeature = _proto(_hid.HidD_SetFeature, wintypes.BOOLEAN, wintypes.HANDLE, ctypes.c_void_p,
                         wintypes.ULONG)
SetupDiGetClassDevsW = _proto(_setupapi.SetupDiGetClassDevsW, wintypes.HANDLE, _P(GUID), wintypes.LPCWSTR,
                              wintypes.HWND, wintypes.DWORD)
SetupDiEnumDeviceInterfaces = _proto(_setupapi.SetupDiEnumDeviceInterfaces, wintypes.BOOL, wintypes.HANDLE,
                                     ctypes.c_void_p, _P(GUID), wintypes.DWORD, _P(SP_DEVICE_INTERFACE_DATA))
SetupDiGetDeviceInterfaceDetailW = _proto(_setupapi.SetupDiGetDeviceInterfaceDetailW, wintypes.BOOL,
                                          wintypes.HANDLE, _P(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p,
                                          wintypes.DWORD, _P(wintypes.DWORD), ctypes.c_void_p)
SetupDiDestroyDeviceInfoList = _proto(_setupapi.SetupDiDestroyDeviceInfoList, wintypes.BOOL, wintypes.HANDLE)
CreateFileW = _proto(_kernel32.CreateFileW, wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                     ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
CloseHandle = _proto(_kernel32.CloseHandle, wintypes.BOOL, wintypes.HANDLE)


def _interface_paths():
    """Todos os device paths de interfaces HID presentes."""
    guid = GUID()
    HidD_GetHidGuid(ctypes.byref(guid))
    info = SetupDiGetClassDevsW(ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if info in (None, INVALID_HANDLE_VALUE):
        return []
    paths = []
    try:
        i = 0
        while True:
            ifd = SP_DEVICE_INTERFACE_DATA()
            ifd.cbSize = ctypes.sizeof(ifd)
            if not SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(guid), i, ctypes.byref(ifd)):
                break
            i += 1
            size = wintypes.DWORD(0)
            SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), None, 0, ctypes.byref(size), None)
            if size.value < 6:
                continue
            buf = ctypes.create_string_buffer(size.value)
            # SP_DEVICE_INTERFACE_DETAIL_DATA_W.cbSize: 8 em 64 bits, 6 em 32 bits
            ctypes.cast(buf, _P(wintypes.DWORD))[0] = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), buf, size, None, None):
                paths.append(ctypes.wstring_at(ctypes.addressof(buf) + 4))
    finally:
        SetupDiDestroyDeviceInfoList(info)
    return paths


def _open(path, access):
    h = CreateFileW(path, access, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
    if h in (None, INVALID_HANDLE_VALUE):
        raise ctypes.WinError(ctypes.get_last_error())
    return h


def _usage_page(h):
    pp = ctypes.c_void_p()
    if not HidD_GetPreparsedData(h, ctypes.byref(pp)):
        return None
    try:
        caps = HIDP_CAPS()
        if HidP_GetCaps(pp, ctypes.byref(caps)) != HIDP_STATUS_SUCCESS:
            return None
        return caps.UsagePage
    finally:
        HidD_FreePreparsedData(pp)


def find_devices(vid, pid, pages):
    """Retorna {nome: path} para cada usage page pedida ({'cmd': 0xFF01, 'data': 0xFF00})."""
    found = {}
    for path in _interface_paths():
        try:
            h = _open(path, 0)  # acesso 0 basta para ler atributos, ate de teclados/mouses
        except OSError:
            continue
        try:
            attrs = HIDD_ATTRIBUTES()
            attrs.Size = ctypes.sizeof(attrs)
            if not HidD_GetAttributes(h, ctypes.byref(attrs)):
                continue
            if attrs.VendorID != vid or attrs.ProductID != pid:
                continue
            page = _usage_page(h)
            for name, want in pages.items():
                if page == want:
                    found.setdefault(name, path)
        finally:
            CloseHandle(h)
    return found


def open_device(path):
    """Abre a interface para escrita. Levanta PermissionError se o Windows negar acesso."""
    try:
        return _open(path, GENERIC_READ | GENERIC_WRITE)
    except OSError as e:
        if getattr(e, "winerror", None) == ERROR_ACCESS_DENIED:
            raise PermissionError(str(e)) from None
        raise


def set_feature(handle, packet):
    buf = ctypes.create_string_buffer(bytes(packet), len(packet))
    if not HidD_SetFeature(handle, buf, len(packet)):
        raise ctypes.WinError(ctypes.get_last_error())


def close(handle):
    CloseHandle(handle)
