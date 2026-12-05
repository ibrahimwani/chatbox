# Factory Desk
Ask questions about manufacturing records and see the rows or passages behind each answer.

## Try the demonstration
Open the app, select **Factory demo.xlsx**, and choose **Was J-104 completed within five days?** Machining took four days. Eight shafts passed inspection and two went back for rework. Open **Show source records** to see how the order, production and inspection sheets fit together.

## Use your records
Upload an Excel workbook (.xlsx), a Word document (.docx), or a PDF with selectable text. Select the files you want to ask about. For Excel, use one table per sheet with column headings in its first populated row. Include job or part identifiers across sheets. Save calculated workbooks in Excel before uploading so their formula results are present. An upload with the same filename replaces the earlier records for that name.

## Gemini and storage
The three sample questions run locally on the original sample data. Other questions send the selected records and your question to Gemini. Gemini interprets general questions, including arithmetic, so use the cited records to check important numbers. Limit each upload to 12 MB. Large selections may need to be split. Chat questions are independent; include the job ID in follow-up questions.

The web app stores extracted records in a session-specific SQLite database. The Windows edition saves them in your user profile under LocalAppData/FactoryDesk. Desktop API keys entered in the app last for that session.

## Run or deploy the web app
Use Python 3.12, install requirements.txt, and run `streamlit run streamlit_app.py`. On Streamlit Community Cloud select this repository and streamlit_app.py. In app Secrets set `GEMINI_API_KEY = "your key"`. Optionally set GEMINI_MODEL to an available Gemini text model. Keep secrets out of GitHub. Use private viewer access for internal records.

## Windows edition
Extract the entire Windows ZIP, then double-click **Start Factory Desk.cmd**. The package includes Python and the document readers. It opens a desktop window. The offline examples work immediately. General questions require internet access and a Gemini key.

## Project files
- streamlit_app.py displays the browser interface.
- desktop.py displays the Windows interface.
- engine.py reads files, stores evidence, and answers questions.
- sample.py creates the five-sheet demonstration workbook.
- test_factory.py checks sample calculations, uploads, and evidence handling.
