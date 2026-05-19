import pytest

from app.services.preprocess import preprocess_file


@pytest.mark.asyncio
async def test_preprocess_image(tmp_path):
    from PIL import Image
    img = Image.new("RGB", (100, 100), "red")
    img_path = tmp_path / "test.png"
    img.save(img_path)

    pages = await preprocess_file("task_x", str(img_path), "image/png")
    assert len(pages) == 1
    assert len(pages[0]) > 0


@pytest.mark.asyncio
async def test_preprocess_pdf(tmp_path):
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=100, height=100)
    page.insert_text((10, 50), "Test", fontsize=12)
    pdf_path = tmp_path / "test.pdf"
    doc.save(str(pdf_path))
    doc.close()

    pages = await preprocess_file("task_x", str(pdf_path), "application/pdf")
    assert len(pages) == 1
    assert len(pages[0]) > 0


@pytest.mark.asyncio
async def test_preprocess_spreadsheet(tmp_path):
    import pandas as pd
    df = pd.DataFrame({"A": [1, 2], "B": ["x", "y"]})
    csv_path = tmp_path / "test.csv"
    df.to_csv(csv_path, index=False)

    pages = await preprocess_file("task_x", str(csv_path), "text/csv")
    assert len(pages) == 1
    assert len(pages[0]) > 0


@pytest.mark.asyncio
async def test_preprocess_unsupported(tmp_path):
    txt_path = tmp_path / "test.txt"
    txt_path.write_text("hello")

    with pytest.raises(ValueError, match="Unsupported"):
        await preprocess_file("task_x", str(txt_path), "text/plain")
