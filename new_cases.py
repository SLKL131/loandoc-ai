"""Build two certificates with the same values and different vehicle labels."""
import fitz
from pipeline import OUT, make_scan

def generate():
    for j in range(3):
        make_scan(0, j)
    for label in ['VIN', 'Vehicle identification number']:
        name = 'reordered' if label == 'VIN' else 'renamed'
        pdf = fitz.open()
        p = pdf.new_page(width=560, height=436)
        p.draw_rect((0, 0, 560, 12), color=None, fill=(0.04, 0.44, 0.33))

        def line(y, txt, size=18, font='helv', x=36):
            p.insert_text((x, y), txt, fontname=font, fontsize=size, color=(0.07, 0.14, 0.26))
        line(52, 'SAMPLE   /   VEHICLE COVERAGE', 13, 'hebo')
        line(100, 'Insurance certificate', 30, 'tibo')
        line(155, 'Policy    PC-73915')
        line(210, label + '    2ABCD57F8KX174586', 16, 'hebo')
        line(265, 'File    AL-2048')
        line(320, 'Applicant    Avery Park')
        line(401, 'FICTIONAL DATA     /     TRAINING EXAMPLE ONLY', 12)
        pix = p.get_pixmap(dpi=150)
        out = fitz.open()
        out.new_page(width=560, height=436).insert_image(p.rect, stream=pix.tobytes('png'))
        out.save(OUT / (name + '.pdf'), deflate=True)
if __name__ == '__main__':
    generate()
