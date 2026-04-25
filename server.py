import asyncio
import os
import json
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field
import tempfile
import base64

# Initialize the MCP Server
mcp = FastMCP("Omni-Video-MCP")

# ---------------------------------------------------------------------
# Pydantic Schemas for Strict Input Validation
# ---------------------------------------------------------------------

class IngestRequest(BaseModel):
    directory_path: str = Field(..., description="Absolute path to the directory containing raw video footage.")

class PreviewRequest(BaseModel):
    file_path: str = Field(..., description="Absolute path to the video file.")
    start_time: float = Field(..., description="Start time in seconds.")
    end_time: float = Field(..., description="End time in seconds.")

class VFXRequest(BaseModel):
    html_content: str = Field(..., description="Pure HTML string representing the visual overlay structure. Hyperframes will render this.")
    css_content: str = Field(..., description="CSS string styling the HTML overlay. Ensure transparent backgrounds where needed.")
    duration_seconds: float = Field(..., description="Duration of the generated animation in seconds.")

class RenderRequest(BaseModel):
    edl_json: str = Field(..., description="JSON string of the Edit Decision List (EDL) containing array of cut segments.")
    lut_path: str | None = Field(None, description="Optional path to a .cube LUT file for color grading.")
    subtitle_style: str | None = Field(None, description="Optional style definition for subtitles (e.g., 'hormozi', 'minimal').")
    output_path: str = Field(..., description="Absolute path where the final rendered .mp4 should be saved.")

# ---------------------------------------------------------------------
# MCP Tool Definitions
# ---------------------------------------------------------------------

from pathlib import Path
import sys
import glob

# Ensure helpers can be imported
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from helpers.transcribe import transcribe_one, load_api_key
    from helpers.pack_transcripts import pack_one_file, render_markdown
    from helpers.timeline_view import render_timeline
except ImportError as e:
    print(f"Warning: Could not import helpers: {e}")


@mcp.tool()
async def omni_video_ingest(request: IngestRequest) -> str:
    """
    Ingests a directory of video files, generates word-level audio transcripts, 
    and constructs a semantic Visual Scene Graph for B-Roll searching.
    Returns the path to the generated project metadata.
    """
    directory = Path(request.directory_path).resolve()
    if not directory.exists():
        return f"Error: Directory {directory} not found."
        
    edit_dir = directory / "edit"
    edit_dir.mkdir(exist_ok=True)
    
    try:
        api_key = load_api_key()
    except Exception as e:
        return f"Error loading ElevenLabs API Key: {e}"
        
    # 1. Audio Transcription & Packing
    video_files = []
    for ext in ["*.mp4", "*.mov", "*.mkv"]:
        video_files.extend(directory.glob(ext))
        
    if not video_files:
        return f"Error: No video files found in {directory}."
        
    packed_entries = []
    for video in video_files:
        try:
            json_path = transcribe_one(video=video, edit_dir=edit_dir, api_key=api_key, verbose=False)
            entry = pack_one_file(json_path, silence_threshold=0.5)
            packed_entries.append(entry)
        except Exception as e:
            return f"Error transcribing {video.name}: {e}"
            
    markdown = render_markdown(packed_entries, silence_threshold=0.5)
    takes_packed_path = edit_dir / "takes_packed.md"
    takes_packed_path.write_text(markdown)
    
    # 2. Visual Scene Graph (Placeholder for Vision Model integration)
    scene_graph_path = edit_dir / "scene_graph.json"
    scene_graph_path.write_text(json.dumps({
        "status": "pending_vision_extraction",
        "message": "Visual Scene Graph generation requires Gemini Flash vision API integration."
    }))
    
    return f"Success: Ingested {len(video_files)} videos. Transcript packed at {takes_packed_path}. Visual Scene Graph stubbed."

@mcp.tool()
async def omni_video_preview(request: PreviewRequest) -> str:
    """
    Generates a filmstrip PNG of the specified video segment. 
    Useful for visually verifying cut boundaries or B-roll placement.
    Returns the absolute path to the generated PNG file.
    """
    video_path = Path(request.file_path).resolve()
    if not video_path.exists():
        return f"Error: File {video_path} not found."
        
    out_dir = video_path.parent / "edit" / "verify"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{video_path.stem}_{request.start_time:.2f}-{request.end_time:.2f}.png"
    
    # Attempt to auto-resolve transcript for shading
    transcript_path = video_path.parent / "edit" / "transcripts" / f"{video_path.stem}.json"
    if not transcript_path.exists():
        transcript_path = None
        
    try:
        render_timeline(
            video=video_path,
            start=request.start_time,
            end=request.end_time,
            out_path=out_path,
            n_frames=10,
            transcript=transcript_path
        )
        return f"Success: Preview generated at {out_path}"
    except Exception as e:
        return f"Error generating preview: {e}"

try:
    from helpers.hyperframes import render_hyperframe
    from helpers.render_engine import render_project
except ImportError as e:
    print(f"Warning: Could not import advanced helpers: {e}")

@mcp.tool()
async def omni_video_generate_vfx(request: VFXRequest) -> str:
    """
    Renders motion graphics (e.g., lower thirds, titles) using Hyperframes.
    Returns the path to the rendered transparent .mov or .webm file.
    """
    out_dir = Path(request.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    
    out_path = out_dir / f"{request.graphic_id}.webm"
    
    try:
        # Await the hyperframe render (Playwright logic)
        final_file = await render_hyperframe(
            html_content=request.html_content, 
            output_path=str(out_path), 
            duration=request.duration_seconds
        )
        return f"Success: Rendered VFX to {final_file}"
    except Exception as e:
        return f"Error rendering VFX: {e}"

@mcp.tool()
async def omni_video_render(request: RenderRequest) -> str:
    """
    Orchestrates the final render pipeline: applies EDL cuts, overlay graphics, 
    LUT color grading, audio restoration, and subtitle burning.
    Returns the path to the final rendered video.
    """
    try:
        final_video = render_project(
            edl=request.edl,
            output_path=request.output_path,
            vfx_overlays=request.vfx_overlays,
            lut_path=request.lut_path,
            apply_audio_restoration=request.audio_restoration,
            subtitles_path=request.subtitles_path
        )
        return f"Success: Rendered final video to {final_video}"
    except Exception as e:
        return f"Error during final render: {e}"

if __name__ == "__main__":
    # Start the server using stdio transport
    mcp.run()
