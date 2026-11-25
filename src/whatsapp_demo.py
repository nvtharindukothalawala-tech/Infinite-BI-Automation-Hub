"""Generate a fictional image for WhatsApp delivery testing."""

from pathlib import Path
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont

from src.report_metadata import LOCAL_TIMEZONE


ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = ROOT / "output/whatsapp_test"

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

OUTPUT_PATH = OUTPUT_DIR / "fictional_sales_report.png"


def generate_test_report():

    image = Image.new(
        "RGB",
        (1200, 850),
        "#FFFFFF",
    )

    draw = ImageDraw.Draw(image)

    title_font = ImageFont.truetype(
        "arialbd.ttf", 38
    )

    body_font = ImageFont.truetype(
        "arial.ttf", 28
    )

    bold_font = ImageFont.truetype(
        "arialbd.ttf", 28
    )

    generated = datetime.now(
        LOCAL_TIMEZONE
    ).strftime("%Y-%m-%d %I:%M:%S %p")

    draw.rectangle(
        (0, 0, 1200, 180),
        fill="#14283F",
    )

    draw.text(
        (35, 25),
        "INFINITE BI - AUTOMATION TEST",
        font=title_font,
        fill="white",
    )

    draw.text(
        (35, 85),
        "Fictional Hourly Sales Report",
        font=body_font,
        fill="white",
    )

    draw.text(
        (35, 130),
        generated + " | Sri Lanka Time",
        font=body_font,
        fill="white",
    )

    rows = [
        ("Reporting Unit", "Today", "Yesterday", "Delta"),
        ("Men's Fashion", 125000, 110000, 15000),
        ("Women's Fashion", 350000, 300000, 50000),
        ("Non-Fashion", 225000, 210000, 15000),
        ("Grand Total", 700000, 620000, 80000),
    ]

    colors = [
        "#38761D",
        "#FFF2CC",
        "#FCE5CD",
        "#D9EAD3",
        "#3C78D8",
    ]

    columns = [25, 425, 675, 925, 1175]

    for index, row in enumerate(rows):

        top = 210 + index * 90

        for col, value in enumerate(row):

            draw.rectangle(
                (
                    columns[col],
                    top,
                    columns[col + 1],
                    top + 90,
                ),
                fill=colors[index],
                outline="#CCCCCC",
            )

            text = (
                f"{value:,.2f}"
                if isinstance(value, int)
                else value
            )

            foreground = (
                "white"
                if index in (0, 4)
                else "#111111"
            )

            font = (
                bold_font
                if index in (0, 4)
                else body_font
            )

            draw.text(
                (
                    columns[col] + 12,
                    top + 28,
                ),
                text,
                font=font,
                fill=foreground,
            )

    draw.text(
        (35, 700),
        "FICTIONAL TEST DATA - NOT A BUSINESS REPORT",
        font=bold_font,
        fill="#CC0000",
    )

    draw.text(
        (35, 755),
        "WhatsApp integration development test",
        font=body_font,
        fill="#444444",
    )

    image.save(OUTPUT_PATH, format="PNG")

    with Image.open(OUTPUT_PATH) as verified:

        assert verified.size == (1200, 850)

        verified.verify()

    print("\n=== WHATSAPP TEST REPORT ===")
    print("Data type: FICTIONAL")
    print("Image dimensions: 1200 x 850")
    print("Image integrity: PASSED")
    print("Real company data accessed: NO")
    print("Output:", OUTPUT_PATH)
    print("\nTEST REPORT GENERATION: SUCCESSFUL")


if __name__ == "__main__":

    generate_test_report()
