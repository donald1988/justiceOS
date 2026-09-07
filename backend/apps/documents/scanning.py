"""Malware scanning abstraction; production swaps in a real antivirus adapter.

The default scanner recognizes only the industry-standard EICAR antivirus test
signature (https://www.eicar.org/) - a harmless string used specifically to
verify antivirus/quarantine pipelines. It is not malware.
"""

from typing import Protocol

EICAR_TEST_SIGNATURE = (
    br"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
)


class ScanResult:
    CLEAN = "CLEAN"
    INFECTED = "INFECTED"


class MalwareScanner(Protocol):
    def scan(self, content: bytes) -> str: ...


class SignatureMalwareScanner:
    def scan(self, content: bytes) -> str:
        if EICAR_TEST_SIGNATURE in content:
            return ScanResult.INFECTED
        return ScanResult.CLEAN


def get_malware_scanner() -> MalwareScanner:
    return SignatureMalwareScanner()
