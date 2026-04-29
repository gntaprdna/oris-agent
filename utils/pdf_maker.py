import markdown
import re
from fpdf import FPDF

class OrisPDF(FPDF):
    def header(self):
        # Tambahkan watermark "ORIS INSIGHT"
        self.set_font('helvetica', 'B', 60)
        self.set_text_color(240, 240, 240)  # Abu-abu sangat muda (transparan)
        
        # Simpan state saat ini
        with self.rotation(45, self.w / 2, self.h / 2):
            # Posisi di tengah halaman
            # Lebar teks kira-kira, offset ke kiri
            self.text(x=self.w/2 - 70, y=self.h/2 + 20, text="ORIS INSIGHT")
            
        # Reset color untuk teks normal
        self.set_text_color(0, 0, 0)
        self.set_y(15)

    def footer(self):
        # Posisi 1.5 cm dari bawah
        self.set_y(-15)
        self.set_font('helvetica', 'I', 8)
        self.set_text_color(128, 128, 128)
        # Halaman nomor
        self.cell(0, 10, f'Page {self.page_no()}', align='C')


def _strip_emojis(text: str) -> str:
    """Hapus karakter unicode di luar jangkauan latin-1 yang tidak didukung font standar FPDF."""
    return text.encode('latin-1', 'ignore').decode('latin-1')


def generate_pdf_report(md_text: str, output_path: str = "/tmp/oris_report.pdf") -> str:
    """
    Konversi Markdown text ke PDF dengan watermark.
    Mengembalikan path ke file PDF yang di-generate.
    """
    # Bersihkan tag [REQUEST_PDF] jika masih ada
    md_text = md_text.replace("[REQUEST_PDF]", "").strip()
    
    # Hapus emoji karena fpdf2 helvetica tidak support unicode emoji
    clean_md = _strip_emojis(md_text)
    
    # Render markdown ke HTML
    html_content = markdown.markdown(clean_md)
    
    # Generate PDF
    pdf = OrisPDF()
    pdf.add_page()
    pdf.set_font("helvetica", size=11)
    
    # Render HTML ke dalam PDF
    pdf.write_html(html_content)
    
    pdf.output(output_path)
    return output_path
