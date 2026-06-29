# media-transcription-tools

Command-line utilities for converting media files to text. Built for processing meeting recordings and presentation decks into searchable, readable transcripts.

## Scripts

### media_to_text.py

Transcribes audio and video files to plain text using OpenAI's Whisper API. Automatically handles large files by chunking them into segments that fit within the API's 20MB limit.

- Accepts MP4 and MP3 input
- Converts video to 64kbps mono audio via ffmpeg before transcription
- Splits large files into chunks, transcribes each, and combines the results
- Outputs a `_transcribed.txt` file alongside the input

Works best when participants begin speaking within the first 30 seconds. Only English has been tested.

### pptx_to_md.py

Extracts all text content from PowerPoint files and converts it to Markdown. Uses Anthropic's Claude Vision API to read text embedded in images on slides.

- Extracts text from text frames, tables, and grouped shapes
- Sends slide images to Claude Vision for OCR on image-based content
- Outputs a `.md` file alongside the input
- Supports `--verbose` / `-v` flag for detailed processing logs

## Setup

### Prerequisites

- Python 3.10+
- [ffmpeg](https://ffmpeg.org/download.html) installed and available on PATH (required for `media_to_text.py`)

### Installation

```bash
git clone https://github.com/alexander-doak/media-transcription-tools.git
cd media-transcription-tools
pip install -r requirements.txt
```

### Configuration

Copy the example environment file and add your API keys:

```bash
cp .env.example .env
```

Edit `.env` with your keys:

- `OPENAI_API_KEY` — required for `media_to_text.py` ([get one here](https://platform.openai.com/api-keys))
- `ANTHROPIC_API_KEY` — required for `pptx_to_md.py` ([get one here](https://console.anthropic.com/settings/keys))

### Usage

```bash
python media_to_text.py
# Prompts for the path to an MP4 or MP3 file

python pptx_to_md.py
# Prompts for the path to a PPTX file

python pptx_to_md.py --verbose
# Same as above with detailed progress output
```

## Project Structure
media-transcription-tools/

├── media_to_text.py      # Audio/video → text transcription

├── pptx_to_md.py         # PowerPoint → Markdown conversion

├── requirements.txt      # Python dependencies

├── .env.example          # Environment variable template

├── LICENSE               # MIT

└── README.md

## License

MIT
