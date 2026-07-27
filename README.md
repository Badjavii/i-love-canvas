<div align="center" class="readme-header">

    <!-- Title -->
    <pre>
    ▗▄▄▄▖▗▖    ▗▄▖ ▗▖  ▗▖▗▄▄▄▖ ▗▄▄▖ ▗▄▖ ▗▖  ▗▖▗▖  ▗▖ ▗▄▖  ▗▄▄▖
      █  ▐▌   ▐▌ ▐▌▐▌  ▐▌▐▌   ▐▌   ▐▌ ▐▌▐▛▚▖▐▌▐▌  ▐▌▐▌ ▐▌▐▌   
      █  ▐▌   ▐▌ ▐▌▐▌  ▐▌▐▛▀▀▘▐▌   ▐▛▀▜▌▐▌ ▝▜▌▐▌  ▐▌▐▛▀▜▌ ▝▀▚▖
    ▗▄█▄▖▐▙▄▄▖▝▚▄▞▘ ▝▚▞▘ ▐▙▄▄▖▝▚▄▄▖▐▌ ▐▌▐▌  ▐▌ ▝▚▞▘ ▐▌ ▐▌▗▄▄▞▘
    </pre>

    <!-- Subtitle -->
    _Local app to download every file from a Canvas course_

    <!-- Badge section -->
    [![Tech](https://img.shields.io/badge/Tech-Flask-94e2d5?labelColor=181825&style=for-the-badge&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
    [![Lan](https://img.shields.io/badge/Lan-Python%203-f5c2e7?labelColor=181825&style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
    [![License](https://img.shields.io/github/license/Badjavii/i-love-canvas?color=a6e3a1&labelColor=181825&style=for-the-badge)](https://github.com/Badjavii/i-love-canvas/blob/main/LICENSE) 

</div>

## About this project

Local app to download every file from a Canvas course in parallel. It was born out of the tedium of clicking through dozens of course files one by one. Instead, you paste your token, pick a course, and it fetches everything for you in the background using a small Flask backend and a handful of parallel worker threads.

## Installation

```bash
pip install -r requirements.txt
```

## Usage

```bash
python app.py
```

Then open in your browser: **http://localhost:5000**

1. Paste your Canvas URL (for example: `modulo7.ucab.edu.ve`).
2. Paste your Access Token (Settings > Approved Integrations in Canvas).
3. Click "Find my courses".
4. Pick the course from the dropdown.
5. Click "Download all files" and let it run in the background.

Files are saved under `downloads/<course name>/`, preserving the same folder
structure they have in Canvas.

## Notes

- Downloads up to 6 files at a time (configurable in `app.py`, `MAX_WORKERS` variable).
- If you stop it midway and run it again, it skips files that were already
  downloaded completely (compares file size).
- The token is never saved to disk: it only lives in the browser's memory
  while the tab is open.
- **Regenerate your token in Canvas** if you ever shared it over chat, email, etc.

## Credits

This project is proudly designed and developed by **Badjavii**, junior developer.
