# Code Citations

## License: unknown
https://github.com/swinful/Code/blob/720f5d9b4a3d09223e4041f9b67fd951a114c458/Python/PSCorePython/exceptional.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?
```


## License: unknown
https://github.com/taixzo/saera/blob/ef9acb6efc84f5c0ebe7bccb26da1495620ee79f/harmattan_hw.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9 825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?:
```


## License: unknown
https://github.com/swinful/Code/blob/720f5d9b4a3d09223e4041f9b67fd951a114c458/Python/PSCorePython/exceptional.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9 825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?
```


## License: unknown
https://github.com/taixzo/saera/blob/ef9acb6efc84f5c0ebe7bccb26da1495620ee79f/harmattan_hw.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9 825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?:
```


## License: unknown
https://github.com/swinful/Code/blob/720f5d9b4a3d09223e4041f9b67fd951a114c458/Python/PSCorePython/exceptional.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9 825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?
```


## License: unknown
https://github.com/taixzo/saera/blob/ef9acb6efc84f5c0ebe7bccb26da1495620ee79f/harmattan_hw.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9 825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?:
```


## License: unknown
https://github.com/swinful/Code/blob/720f5d9b4a3d09223e4041f9b67fd951a114c458/Python/PSCorePython/exceptional.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9 825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?
```


## License: unknown
https://github.com/taixzo/saera/blob/ef9acb6efc84f5c0ebe7bccb26da1495620ee79f/harmattan_hw.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9 825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?:
```


## License: unknown
https://github.com/swinful/Code/blob/720f5d9b4a3d09223e4041f9b67fd951a114c458/Python/PSCorePython/exceptional.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9 825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?:
```


## License: unknown
https://github.com/taixzo/saera/blob/ef9acb6efc84f5c0ebe7bccb26da1495620ee79f/harmattan_hw.py

```
I see multiple issues:

1. **Bullet list not breaking properly** - "Store: Zaveri House..." should be its own chunk, but it's combined
2. **Phone number has space** - "9 825514007" should be "9825514007" (space after first digit)
3. **Instagram + sentence not breaking** - After "@mirwah" should start a new chunk with "If you'd like..."

Let me trace the root causes:

**Issue 1: Bullet chunking**
The regex pattern only matches if there's ANOTHER bullet after it. The last bullet doesn't have a next bullet, so it doesn't break.

**Issue 2: Phone number space**
Likely from digit conversion function adding spaces when converting digit names.

**Issue 3: Sentence breaking**
Need to add logic to break after lists before new sentences.

Here's what needs to be fixed in [services/tts_chunking.py](services/tts_chunking.py):

```python
def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    """
    # Pattern: match bullet items including the last one if followed by regular text
    # Look for: \n• [content] followed by either another \n• OR \n[non-bullet]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES)
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        # Return digits WITHOUT spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?:
```

