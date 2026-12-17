"""Read complete provincial exports before selecting any fields or grouping rows."""
import csv
import io


def directory_rows(data, required, name):
    reader = csv.reader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    try:
        headers = next(reader, [])
        if not required.issubset(headers) or len(set(headers)) != len(headers):
            raise ValueError(f'{name} directory CSV headers missing or duplicated')
        for row in reader:
            if not row:  # A blank physical line outside a quoted field.
                continue
            if len(row) != len(headers):
                raise ValueError(f'{name} directory CSV line {reader.line_num}: '
                                 f'expected {len(headers)} fields, received {len(row)}')
            yield dict(zip(headers, row))
    except csv.Error as error:
        raise ValueError(f'{name} directory CSV line {reader.line_num}: {error}') from error
