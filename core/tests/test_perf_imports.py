"""Mesure de volume des imports (PERF=1). Rapports GÉNÉRÉS (synthétiques) de plusieurs milliers de résultats :
temps total (parsing + enregistrement), mémoire Python de pointe (tracemalloc), réimport (mise à jour)."""

import json
import os
import time

import pytest

from tests.test_p3a_importers import _run, env  # noqa: F401

pytestmark = pytest.mark.skipif(os.environ.get("PERF") != "1", reason="PERF=1 requis")


def nmap_xml(hosts: int) -> bytes:
    out = ['<?xml version="1.0"?><nmaprun scanner="nmap" version="7.94">']
    for i in range(hosts):
        ip = f"192.168.1.{1 + i % 250}"
        out.append(f'<host><status state="up"/><address addr="{ip}" addrtype="ipv4"/><ports>'
                   + "".join(f'<port protocol="tcp" portid="{p}"><state state="open"/><service name="s{p}" product="p" version="1.{i % 9}"/></port>'
                             for p in range(1000, 1020)) + "</ports></host>")
    out.append("</nmaprun>")
    return "".join(out).encode()


def trivy_json(n: int) -> bytes:
    vulns = [{"VulnerabilityID": f"CVE-2024-{10000 + i}", "PkgName": f"pkg{i % 300}", "InstalledVersion": "1.0",
              "FixedVersion": "1.1", "Severity": ["LOW", "MEDIUM", "HIGH", "CRITICAL"][i % 4], "Title": f"Faille {i}"}
             for i in range(n)]
    return json.dumps({"SchemaVersion": 2, "Results": [{"Target": "img (debian)", "Class": "os-pkgs", "Type": "debian",
                                                      "Vulnerabilities": vulns}]}).encode()


def openvas_xml(n: int) -> bytes:
    res = "".join(f'<result><host>192.168.1.{1 + i % 250}</host><port>{1000 + i % 60000}/tcp</port>'
                  f'<nvt oid="1.3.6.1.4.1.25623.1.0.{i}"><name>Test {i}</name></nvt><severity>{(i % 100) / 10:.1f}</severity></result>'
                  for i in range(n))
    return f"<report id='r'><results>{res}</results></report>".encode()


CASES = {"nmap": ("reports/nmap/big.xml", lambda: nmap_xml(250)),  # 250 hôtes x 20 ports
         "trivy": ("reports/trivy/big.json", lambda: trivy_json(5000)),
         "openvas": ("reports/openvas/big.xml", lambda: openvas_xml(5000))}  # fmt: skip


def peak_rss_mb() -> float:
    """Pic de mémoire résidente du processus de test (Windows : PeakWorkingSetSize ; Linux : ru_maxrss)."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t),
                        ("d", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]  # fmt: skip

        pmc = PMC()
        pmc.cb = ctypes.sizeof(pmc)
        k32, psapi = ctypes.WinDLL("kernel32"), ctypes.WinDLL("psapi")
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), wintypes.DWORD]
        psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        return pmc.PeakWorkingSetSize / 2**20
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


@pytest.mark.parametrize("tool", sorted(CASES))
def test_volume(client, env, tool, capsys):  # noqa: F811
    path, make = CASES[tool]
    data = make()
    before = peak_rss_mb()
    t = time.perf_counter()
    rep, obs = _run(client, env, tool, path, data)
    first = time.perf_counter() - t
    peak = peak_rss_mb()
    assert rep["status"] == "success", rep["results"]
    t = time.perf_counter()
    _run(client, env, tool, path, data)
    second = time.perf_counter() - t
    with capsys.disabled():
        print(f"\nPERF {tool}: rapport {len(data)/1e6:.2f} Mo, import {first:.1f}s, réimport {second:.1f}s, "
              f"pic mémoire du processus {peak:.0f} Mo (avant : {before:.0f} Mo)")
