from io import BytesIO
from unittest import TestCase, main
from unittest.mock import patch
from docx import Document
from engine import EXAMPLES, answer, database, extract, ingest
from sample import sample_bytes

class FactoryTests(TestCase):
    def setUp(self):
        self.db = database()
        self.name = "Factory demo.xlsx"
        ingest(self.db,self.name,sample_bytes())
    def tearDown(self):
        self.db.close()
    def test_flow(self):
        for question,expected,n in zip(EXAMPLES,["4 elapsed days","2,000","22 units"],[3,1,1]):
            reply,refs=answer(self.db,question,[self.name])
            self.assertIn(expected,reply)
            self.assertEqual(len(refs),n)
    def test_reupload(self):
        ingest(self.db,self.name,sample_bytes())
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM evidence").fetchone()[0],5)
    def test_word(self):
        buf=BytesIO()
        doc=Document()
        doc.add_paragraph("Inspection J-104")
        doc.add_table(rows=1,cols=1).cell(0,0).text="Diameter above tolerance"
        doc.save(buf)
        self.assertEqual(ingest(self.db,"Quality.docx",buf.getvalue()),2)
        with patch("engine.gemini",return_value=("ok",[])) as api:
            answer(self.db,"Why?",["Quality.docx"],"test")
            self.assertEqual(len(api.call_args.args[2]),2)
    def test_missing_key(self):
        with self.assertRaisesRegex(ValueError,"API key"):
            answer(self.db,"Which jobs need rework?",[self.name])
    def test_invalid_pdf(self):
        with self.assertRaises(Exception):
            list(extract("bad.pdf",b"invalid"))

if __name__=="__main__":
    main()
