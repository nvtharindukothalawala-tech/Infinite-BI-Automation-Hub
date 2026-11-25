"""Semi-automated WhatsApp report delivery assistant."""

import argparse
import time
from io import BytesIO
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]

DEMO_IMAGE = (
    ROOT
    / "output"
    / "whatsapp_test"
    / "fictional_sales_report.png"
)


def copy_image_to_clipboard(image_path):

    import win32clipboard
    import win32con

    image_path = Path(image_path).resolve()

    if not image_path.is_file():

        raise FileNotFoundError(
            f"Image not found: {image_path}"
        )

    with Image.open(image_path) as image:

        image.verify()

    with Image.open(image_path) as image:

        width, height = image.size

        buffer = BytesIO()

        image.convert("RGB").save(
            buffer,
            format="BMP"
        )

        # Windows CF_DIB does not use the BMP file header.
        image_data = buffer.getvalue()[14:]

        buffer.close()

    clipboard_open = False

    for attempt in range(10):

        try:

            win32clipboard.OpenClipboard()

            clipboard_open = True

            break

        except Exception:

            time.sleep(0.2)

    if not clipboard_open:

        raise RuntimeError(
            "Windows clipboard is currently unavailable."
        )

    try:

        win32clipboard.EmptyClipboard()

        win32clipboard.SetClipboardData(
            win32con.CF_DIB,
            image_data
        )

        if not win32clipboard.IsClipboardFormatAvailable(
            win32con.CF_DIB
        ):

            raise RuntimeError(
                "Clipboard image verification failed."
            )

        copied = win32clipboard.GetClipboardData(
            win32con.CF_DIB
        )

        if bytes(copied) != image_data:

            raise RuntimeError(
                "Clipboard image integrity check failed."
            )

    finally:

        win32clipboard.CloseClipboard()

    return {
        "path": str(image_path),
        "width": width,
        "height": height,
        "clipboard_verified": True,
    }


def run_demo():

    from src.whatsapp_demo import generate_test_report

    generate_test_report()

    result = copy_image_to_clipboard(DEMO_IMAGE)

    print("\n=== WHATSAPP DELIVERY ASSISTANT ===")
    print("Mode: FICTIONAL DEMO")
    print("Image:", Path(result["path"]).name)

    print(
        "Dimensions:",
        result["width"],
        "x",
        result["height"]
    )

    print("Clipboard integrity: PASSED")
    print("Image copied: YES")
    print("Company data accessed: NO")
    print("Messages sent automatically: NO")

    print("\nNEXT ACTIONS:")
    print("1. Open your WhatsApp TEST group.")
    print("2. Press Ctrl + V.")
    print("3. Review the image preview.")
    print("4. Send manually if approved.")

    print("\nDELIVERY PREPARATION: SUCCESSFUL")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Manual WhatsApp delivery assistant."
    )

    parser.add_argument(
        "--demo",
        action="store_true",
        help="Copy a fictional test report."
    )

    args = parser.parse_args()

    if args.demo:

        run_demo()

    else:

        parser.print_help()
