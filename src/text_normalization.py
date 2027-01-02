"""Small, conservative text normalization helpers for scraped public content."""


def repair_utf8_mojibake(value: str) -> str:
    """Repair UTF-8 byte sequences that were already decoded as Latin-1.

    Only valid 2–4 byte UTF-8 sequences represented as U+00xx characters are
    converted. Ordinary Unicode text is left untouched.
    """
    if not value:
        return value
    output = []
    index = 0
    while index < len(value):
        lead = ord(value[index])
        if 0xC2 <= lead <= 0xF4:
            length = 2 if lead <= 0xDF else 3 if lead <= 0xEF else 4
            chunk = value[index:index + length]
            byte_values = [ord(char) for char in chunk]
            if (
                len(chunk) == length
                and all(byte <= 0xFF for byte in byte_values)
                and all(0x80 <= byte <= 0xBF for byte in byte_values[1:])
            ):
                try:
                    output.append(bytes(byte_values).decode("utf-8"))
                    index += length
                    continue
                except UnicodeDecodeError:
                    pass
        output.append(value[index])
        index += 1
    return "".join(output)
