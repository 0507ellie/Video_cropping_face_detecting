# Meeting Video Cropper

A Python tool to extract and track a single participant's video tile from meeting recordings (Zoom, Teams, etc.).

## What It Does

Automatically tracks and crops a selected participant's video tile from a grid-view meeting recording, producing a video showing only that person throughout the meeting.

## Requirements

```bash
pip install opencv-contrib-python numpy pillow
```

**Note:** Requires `opencv-contrib-python` (not `opencv-python`) for CSRT tracker support.

## Usage

1. **Run the application:**
   ```bash
   python meeting_video_cropper.py
   ```

2. **Load your video:**
   - Click "Load Video" and select your meeting recording

3. **Select the tile to track:**
   - Click "Select/Reselect Tile" (or press `S`)
   - Draw a rectangle around the participant's video tile
   - Press `Space` or click "Play/Pause" to start tracking

4. **Add keyframes as needed:**
   - If tracking fails or the tile moves significantly, pause and reselect
   - The tool interpolates between keyframes for smooth tracking

5. **Export:**
   - Click "Export Cropped" to save the cropped video

## Keyboard Shortcuts

- `Space` - Play/Pause
- `S` - Start tile selection

## Features

- **CSRT object tracking** - Robust tracking between keyframes
- **Multiple keyframes** - Set reference points when grid layout changes
- **Interpolation** - Smooth transitions between keyframes
- **Face detection** - Visual guides (magenta boxes) to help identify participants
- **Timeline scrubbing** - Navigate and preview tracking accuracy

## Troubleshooting

If tracking is lost, the video pauses automatically. Click "Select/Reselect Tile" to correct the selection and continue.
