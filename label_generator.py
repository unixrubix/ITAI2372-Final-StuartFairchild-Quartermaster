#!/usr/bin/env python3
"""Generate one 1 x 1 inch ODT page per CSV record."""
import argparse
import csv
import sys
from pathlib import Path
from odf.opendocument import OpenDocumentText
from odf.style import (Style, PageLayout, PageLayoutProperties, MasterPage,
                       ParagraphProperties, TextProperties, FontFace)
from odf.text import P, LineBreak
from odf.teletype import addTextToElement

FIELDS = ('room_name', 'device_identifier', 'device_identifier_line_2',
          'manufacturer_name', 'manufacturer_name_line_2', 'model_name')


TEMPLATES = ('edge', 'center')

def validate_template(value):
    if value not in TEMPLATES:
        raise ValueError('Invalid layout template')
    return value

def generate(source, destination, template='edge'):
    validate_template(template)
    doc = OpenDocumentText()
    doc.fontfacedecls.addElement(FontFace(name='Liberation Serif',
                                         fontfamily='Liberation Serif',
                                         fontfamilygeneric='roman'))
    layout = PageLayout(name='LabelPage')
    layout.addElement(PageLayoutProperties(pagewidth='1in', pageheight='1in',
                                           margin='0in', printorientation='portrait'))
    doc.automaticstyles.addElement(layout)
    doc.masterstyles.addElement(MasterPage(name='LabelMaster', pagelayoutname=layout))
    for name, new_page, offset in [(prefix + str(n), page, n) for prefix, page in [('FirstLabel', False), ('NextLabel', True)] for n in range(7)]:
        style = Style(name=name, family='paragraph', masterpagename='LabelMaster')
        props = dict(margin='0in', padding='0in', textalign='center',
                     lineheight='12pt', orphans='1', widows='1')
        if offset:
            props['margintop'] = f'{offset * 6}pt'
        if new_page:
            props['breakbefore'] = 'page'
        style.addElement(ParagraphProperties(**props))
        style.addElement(TextProperties(fontname='Liberation Serif',
                                        fontsize='10pt', fontweight='normal'))
        doc.styles.addElement(style)
    count = 0
    with open(source, encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError('CSV has no header.')
        reader.fieldnames = [h.strip() for h in reader.fieldnames]
        missing = set(FIELDS) - set(reader.fieldnames)
        if missing:
            raise ValueError('Missing CSV columns: ' + ', '.join(sorted(missing)))
        for row in reader:
            if None in row or any(row.get(f) is None for f in FIELDS):
                raise ValueError(f'CSV line {reader.line_num}: incorrect number of fields')
            values = [row[f].strip() for f in FIELDS]
            if not any(values):
                continue
            for field, value in zip(FIELDS, values):
                if '\n' in value or '\r' in value:
                    raise ValueError(f'CSV line {reader.line_num}: {field} contains a newline')
                if len(value) > 16:
                    print(f'Warning: CSV line {reader.line_num}, {field}: '
                          f'{len(value)} characters; check for wrapping.', file=sys.stderr)
            top = [v for v in values[:3] if v]
            bottom = [v for v in values[3:] if v]
            lines = top + [''] * (6 - len(top) - len(bottom)) + bottom
            offset = 0
            if template == 'center':
                lines = top + bottom
                offset = 6 - len(lines)
            paragraph = P(stylename=('FirstLabel' if count == 0 else 'NextLabel') + str(offset))
            for i, line in enumerate(lines):
                if i:
                    paragraph.addElement(LineBreak())
                # Nonbreaking spaces preserve otherwise empty line slots.
                addTextToElement(paragraph, line or '\u00a0')
            doc.text.addElement(paragraph)
            count += 1
    if not count:
        raise ValueError('CSV contains no nonempty label records.')
    doc.save(str(destination), addsuffix=False)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv_file', type=Path)
    parser.add_argument('output', type=Path, nargs='?')
    parser.add_argument('--template', choices=TEMPLATES, default='edge')
    args = parser.parse_args()
    output = args.output or args.csv_file.with_suffix('.odt')
    if output.suffix.lower() != '.odt' or output.resolve() == args.csv_file.resolve():
        parser.error('Output must be a separate .odt file.')
    try:
        count = generate(args.csv_file, output, args.template)
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(1, f'Error: {exc}\n')
    print(f'Created {count} labels: {output}')

if __name__ == '__main__':
    main()
