"""Read-only frontend integration and security verification."""

import hashlib
import subprocess

from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from io import BytesIO

import httpx

from PIL import Image
from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]

FRONTEND = ROOT / "frontend"

BACKEND_URL = "http://127.0.0.1:8000"

FRONTEND_URL = "http://127.0.0.1:3000"


class VerificationFailure(Exception):
    pass


def require(condition):

    if not condition:
        raise VerificationFailure(
            "Verification condition failed."
        )


def read_environment():

    settings = {}

    path = FRONTEND / ".env.local"

    for line in path.read_text(
        encoding="utf-8-sig"
    ).splitlines():

        if line.strip().startswith("#"):
            continue

        key, separator, value = line.partition("=")

        if separator:
            settings[key.strip()] = value.strip()

    token = settings.get(
        "INFINITE_REPORT_API_TOKEN", ""
    )

    require(len(token) >= 32)

    require(
        settings.get("INFINITE_API_BASE_URL")
        == BACKEND_URL
    )

    return token


class ScriptParser(HTMLParser):

    def __init__(self):

        super().__init__()

        self.scripts = set()

    def handle_starttag(self, tag, attrs):

        if tag != "script":
            return

        attributes = dict(attrs)

        source = attributes.get("src", "")

        if source.startswith("/_next/static/"):
            self.scripts.add(source)


def git(*args):

    return subprocess.run(
        ["git", "-C", str(ROOT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def main():

    print("\n=== FRONTEND SECURITY VERIFICATION ===")

    token = read_environment()

    secret = token.encode()

    results = Counter()

    script_urls = set()

    report_context = {}

    def check(name, function):

        try:
            function()

        except Exception as error:

            results["FAILED"] += 1

            # Do not print raw exception content.
            print(
                f"[FAIL] {name} "
                f"({type(error).__name__})"
            )

        else:

            results["PASSED"] += 1

            print(f"[PASS] {name}")


    with (
        httpx.Client(
            base_url=BACKEND_URL,
            headers={"X-API-Key": token},
            timeout=30,
            trust_env=False,
            follow_redirects=False,
        ) as backend,

        httpx.Client(
            base_url=BACKEND_URL,
            timeout=30,
            trust_env=False,
            follow_redirects=False,
        ) as anonymous,

        httpx.Client(
            base_url=FRONTEND_URL,
            timeout=60,
            trust_env=False,
            follow_redirects=False,
        ) as frontend,
    ):

        def no_secret(response):

            require(secret not in response.content)

            require(
                all(
                    token not in str(value)
                    for value in response.headers.values()
                )
            )

        def api(endpoint, params=None):

            response = backend.get(
                endpoint,
                params=params,
            )

            require(response.status_code == 200)

            require(
                "no-store" in response.headers.get(
                    "Cache-Control", ""
                )
            )

            no_secret(response)

            return response.json()


        print("\n=== 1. FRONTEND ROUTES ===")

        routes = {
            "/": "Overview",
            "/revenue": "Revenue Analytics",
            "/brands": "Brand Performance",
            "/groups": "Business Groups",
            "/reports": "Report Center",
            "/deliveries": "Delivery Center",
            "/batches": "Batch Management",
            "/system": "System Monitoring",
        }

        def verify_page(path, expected):

            response = frontend.get(path)

            require(response.status_code == 200)

            require(
                "text/html" in response.headers.get(
                    "Content-Type", ""
                )
            )

            no_secret(response)

            require(expected in response.text)

            require(
                "Development" in response.text
            )

            parser = ScriptParser()

            parser.feed(response.text)

            script_urls.update(parser.scripts)


        for path, expected in routes.items():

            check(
                f"Dashboard route {path}",
                lambda p=path, e=expected:
                    verify_page(p, e),
            )


        def verify_not_found():

            response = frontend.get(
                "/security-test-nonexistent-page"
            )

            require(response.status_code == 404)

            no_secret(response)

            require(
                "Page Not Found" in response.text
            )


        check(
            "Unknown route returns safe 404",
            verify_not_found,
        )


        print("\n=== 2. BROWSER CREDENTIAL PROTECTION ===")

        def verify_public_scripts():

            require(len(script_urls) > 0)

            for source in sorted(script_urls):

                parsed = urlsplit(source)

                require(not parsed.scheme)
                require(not parsed.netloc)

                require(
                    parsed.path.startswith(
                        "/_next/static/"
                    )
                )

                response = frontend.get(source)

                require(response.status_code == 200)

                no_secret(response)

            print(
                "       Public scripts inspected:",
                len(script_urls),
            )


        check(
            "Referenced browser JavaScript has no API token",
            verify_public_scripts,
        )


        def verify_static_build():

            candidates = [
                FRONTEND / ".next" / "static",
                FRONTEND / ".next" / "dev" / "static",
            ]

            inspected = 0

            for directory in candidates:

                if not directory.is_dir():
                    continue

                for path in directory.rglob("*"):

                    if not path.is_file():
                        continue

                    if path.suffix not in (
                        ".js", ".map", ".json", ".css"
                    ):
                        continue

                    require(
                        secret not in path.read_bytes()
                    )

                    inspected += 1

            require(inspected > 0)

            print(
                "       Static assets inspected:",
                inspected,
            )


        check(
            "Static build assets contain no API token",
            verify_static_build,
        )


        print("\n=== 3. BACKEND AUTHENTICATION ===")

        protected = [
            "/api/system/status",
            "/api/snapshots",
            "/api/snapshots/latest",
            "/api/batches/status",
            "/api/batches/history",
            "/api/batches/latest",
            "/api/deliveries",
            "/api/deliveries/latest",
        ]

        def reject_missing_token(endpoint):

            response = anonymous.get(endpoint)

            require(response.status_code == 401)

            no_secret(response)


        def reject_invalid_token(endpoint):

            response = anonymous.get(
                endpoint,
                headers={
                    "X-API-Key": "invalid-test-token"
                },
            )

            require(response.status_code == 401)

            no_secret(response)


        for endpoint in protected:

            check(
                f"Missing token blocked: {endpoint}",
                lambda e=endpoint:
                    reject_missing_token(e),
            )

            check(
                f"Invalid token blocked: {endpoint}",
                lambda e=endpoint:
                    reject_invalid_token(e),
            )


        def public_health():

            response = anonymous.get("/api/health")

            require(response.status_code == 200)

            require(
                response.json()["status"] == "healthy"
            )

            no_secret(response)


        check(
            "Public health endpoint is available",
            public_health,
        )


        print("\n=== 4. OPERATIONAL SAFETY ===")

        def verify_health_flags():

            health = api("/api/health")

            require(
                health["batch_execution_enabled"] is False
            )

            require(
                health["distribution_enabled"] is False
            )


        def verify_infrastructure_flags():

            status = api("/api/system/status")

            safety = status["safety"]

            require(
                safety["batch_execution_enabled"] is False
            )

            require(
                safety["distribution_enabled"] is False
            )

            require(
                safety["automatic_whatsapp_sending"] is False
            )


        def verify_batch_flags():

            readiness = api("/api/batches/status")

            history = api("/api/batches/history")

            require(
                readiness["batch_execution_enabled"] is False
            )

            require(
                readiness["distribution_enabled"] is False
            )

            require(
                history["batch_execution_enabled"] is False
            )

            require(
                history["total"] ==
                len(history["batches"])
            )

            require(
                all(
                    batch["distribution_enabled"] is False
                    for batch in history["batches"]
                )
            )


        def verify_delivery_flags():

            history = api("/api/deliveries")

            require(
                history["delivery_actions_enabled"] is False
            )

            require(
                history["automatic_whatsapp_sending"] is False
            )

            require(
                all(
                    item["distribution_enabled"] is False
                    and
                    item["delivery_actions_enabled"] is False
                    for item in history["deliveries"]
                )
            )


        check(
            "Backend execution and distribution disabled",
            verify_health_flags,
        )

        check(
            "Infrastructure safety flags disabled",
            verify_infrastructure_flags,
        )

        check(
            "Batch execution restrictions preserved",
            verify_batch_flags,
        )

        check(
            "WhatsApp delivery restrictions preserved",
            verify_delivery_flags,
        )


        print("\n=== 5. REPORT FILE INTEGRITY ===")

        def load_report_context():

            batch = api("/api/batches/latest")

            require(batch["status"] == "COMPLETED")

            report = api(
                "/api/reports/latest",
                params={
                    "report_date": batch["report_date"]
                },
            )

            require(
                report["batch_id"] == batch["batch_id"]
            )

            require(
                report["run_id"] == batch["run_id"]
            )

            require(
                report["integrity_verified"] is True
            )

            require(
                report["distribution_enabled"] is False
            )

            require(
                report["file_access_requires_token"] is True
            )

            report_context.update(report)


        check(
            "Latest report identity validated",
            load_report_context,
        )


        def report_params(kind):

            require(bool(report_context))

            return {
                "report_date": report_context["report_date"],
                "batch_id": report_context["batch_id"],
                "kind": kind,
            }


        def verify_report_file(kind):

            params = report_params(kind)

            backend_params = {
                "report_date": params["report_date"],
                "batch_id": params["batch_id"],
            }

            if kind in ("image", "png"):

                endpoint = "/api/reports/image"

                expected_type = "image/png"

            else:

                endpoint = "/api/reports/download"

                backend_params["variant"] = kind

                expected_type = (
                    "application/vnd.openxmlformats-"
                    "officedocument.spreadsheetml.sheet"
                )

            original = backend.get(
                endpoint,
                params=backend_params,
            )

            result = frontend.get(
                "/api/report-files",
                params=params,
            )

            require(original.status_code == 200)

            require(result.status_code == 200)

            no_secret(result)

            require(
                original.content == result.content
            )

            checksum = hashlib.sha256(
                result.content
            ).hexdigest()

            require(
                result.headers.get("X-Report-SHA256")
                == checksum
            )

            require(
                result.headers.get("X-Distribution-Enabled")
                == "false"
            )

            require(
                result.headers.get("X-Content-Type-Options")
                == "nosniff"
            )

            require(
                "no-store" in result.headers.get(
                    "Cache-Control", ""
                )
            )

            require(
                expected_type in result.headers.get(
                    "Content-Type", ""
                )
            )

            # HTTP responses may use fixed-length or chunked framing.
            declared_length = result.headers.get("Content-Length")

            transfer_encoding = result.headers.get(
                "Transfer-Encoding", ""
            ).strip().lower()

            content_encoding = result.headers.get(
                "Content-Encoding", "identity"
            ).strip().lower()

            if declared_length is not None:

                require(not transfer_encoding)

                require(declared_length.isdigit())

                if content_encoding in ("", "identity"):
                    require(
                        int(declared_length) == len(result.content)
                    )

            else:

                require(
                    transfer_encoding == "chunked"
                    or result.http_version in ("HTTP/2", "HTTP/3")
                )

            # Independent decoded-body validation remains mandatory.
            require(
                len(original.content) == len(result.content)
            )

            disposition = result.headers.get(
                "Content-Disposition", ""
            )

            require(
                disposition.startswith(
                    "inline"
                    if kind == "image"
                    else "attachment"
                )
            )

            if kind in ("image", "png"):

                require(
                    checksum.lower()
                    == report_context["sha256"].lower()
                )

                require(
                    len(result.content)
                    == report_context["size_bytes"]
                )

                with Image.open(
                    BytesIO(result.content)
                ) as image:

                    require(image.format == "PNG")

                    require(
                        image.size == (
                            report_context["width"],
                            report_context["height"],
                        )
                    )

                    image.verify()

            else:

                workbook = load_workbook(
                    BytesIO(result.content),
                    read_only=True,
                    data_only=False,
                )

                try:

                    formulas = sum(
                        cell.data_type == "f"
                        for sheet in workbook.worksheets
                        for row in sheet.iter_rows()
                        for cell in row
                    )

                    require(
                        formulas > 0
                        if kind == "formula"
                        else formulas == 0
                    )

                finally:

                    workbook.close()


        for kind in (
            "image",
            "png",
            "formula",
            "values",
        ):

            check(
                f"Report integrity: {kind}",
                lambda k=kind:
                    verify_report_file(k),
            )


        def verify_direct_file_authentication():

            params = report_params("image")

            response = anonymous.get(
                "/api/reports/image",
                params={
                    "report_date": params["report_date"],
                    "batch_id": params["batch_id"],
                },
            )

            require(response.status_code == 401)

            no_secret(response)


        check(
            "Direct backend report access requires token",
            verify_direct_file_authentication,
        )


        print("\n=== 6. INVALID REQUEST PROTECTION ===")

        def invalid_request(
            modifications,
            expected_status,
            headers=None,
        ):

            params = report_params("image")

            params.update(modifications)

            response = frontend.get(
                "/api/report-files",
                params=params,
                headers=headers,
            )

            require(
                response.status_code == expected_status
            )

            no_secret(response)


        invalid_cases = [
            (
                "Invalid file type",
                {"kind": "invalid"},
                400,
            ),
            (
                "Invalid reporting date",
                {"report_date": "not-a-date"},
                400,
            ),
            (
                "Path traversal",
                {"batch_id": "../database"},
                400,
            ),
            (
                "Invalid archive identity",
                {"batch_id": "unknown_batch"},
                409,
            ),
            (
                "Arbitrary URL injection",
                {"url": "https://example.com"},
                400,
            ),
        ]

        for name, modifications, expected in invalid_cases:

            check(
                name,
                lambda m=modifications, e=expected:
                    invalid_request(m, e),
            )


        def duplicate_params():

            params = report_params("image")

            pairs = list(params.items())

            pairs.append(("kind", "formula"))

            response = frontend.get(
                "/api/report-files",
                params=pairs,
            )

            require(response.status_code == 400)

            no_secret(response)


        def missing_params():

            response = frontend.get(
                "/api/report-files"
            )

            require(response.status_code == 400)

            no_secret(response)


        check(
            "Duplicate query parameters rejected",
            duplicate_params,
        )

        check(
            "Missing query parameters rejected",
            missing_params,
        )

        check(
            "Cross-site report request blocked",
            lambda: invalid_request(
                {},
                403,
                {"Sec-Fetch-Site": "cross-site"},
            ),
        )


        def invalid_host():

            response = frontend.get(
                "/api/report-files",
                params=report_params("image"),
                headers={
                    "Host": "untrusted.example"
                },
            )

            require(
                response.status_code in (400, 403)
            )

            no_secret(response)


        check(
            "Untrusted report request host blocked",
            invalid_host,
        )


    print("\n=== 7. GIT REPOSITORY PROTECTION ===")

    def environment_ignored():

        result = git(
            "check-ignore",
            "frontend/.env.local",
        )

        require(result.returncode == 0)


    def environment_not_tracked():

        result = git(
            "ls-files",
            "--",
            "frontend/.env.local",
        )

        require(result.returncode == 0)

        require(not result.stdout.strip())


    def generated_directories_not_tracked():

        result = git(
            "ls-files",
            "--",
            "frontend/node_modules",
            "frontend/.next",
            ".venv",
        )

        require(result.returncode == 0)

        require(not result.stdout.strip())


    def tracked_source_has_no_current_token():

        result = git("ls-files", "-z")

        require(result.returncode == 0)

        inspected = 0

        for name in result.stdout.split("\0"):

            if not name:
                continue

            path = ROOT / name

            if not path.is_file():
                continue

            if path.stat().st_size > 10 * 1024 * 1024:
                continue

            require(
                secret not in path.read_bytes()
            )

            inspected += 1

        require(inspected > 0)

        print(
            "       Tracked files inspected:",
            inspected,
        )


    check(
        "Frontend environment file ignored by Git",
        environment_ignored,
    )

    check(
        "Frontend environment file not tracked",
        environment_not_tracked,
    )

    check(
        "Generated directories not tracked",
        generated_directories_not_tracked,
    )

    check(
        "Current API token absent from scanned tracked files",
        tracked_source_has_no_current_token,
    )


    print("\n=== FINAL TEST SUMMARY ===")

    print("Passed:", results["PASSED"])

    print("Failed:", results["FAILED"])

    print("Total:", sum(results.values()))

    print("\nAPI credentials printed: NO")
    print("Financial amounts printed: NO")
    print("Report downloads saved to disk: NO")
    print("Operational POST requests executed: NO")
    print("Batch execution requested: NO")
    print("WhatsApp messages sent: NO")

    if results["FAILED"]:

        print("\nFRONTEND SECURITY VERIFICATION FAILED")

        return 1

    print("\nALL FRONTEND SECURITY CHECKS PASSED")

    return 0


if __name__ == "__main__":

    try:

        raise SystemExit(main())

    except Exception as error:

        print(
            "Verification could not start:",
            type(error).__name__,
        )

        raise SystemExit(1)
