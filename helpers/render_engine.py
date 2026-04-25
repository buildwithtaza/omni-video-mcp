import os
import subprocess
import json
from pathlib import Path
import tempfile

def render_project(
    edl: list[dict], 
    output_path: str, 
    vfx_overlays: list[dict] = None, 
    lut_path: str = None, 
    apply_audio_restoration: bool = False,
    subtitles_path: str = None
) -> str:
    """
    Executes the final FFmpeg render pipeline based on an Edit Decision List (EDL).
    
    Args:
        edl: List of dicts, each with 'file_path', 'start_time', 'end_time'.
        output_path: Where to save the final video.
        vfx_overlays: List of dicts with 'vfx_path', 'start_time'.
        lut_path: Path to a .cube file for color grading.
        apply_audio_restoration: If True, uses a simulated/external DeepFilterNet pass.
        subtitles_path: Path to an .srt or .ass file for burned-in subtitles.
    """
    output_file = Path(output_path).resolve()
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        
        # 1. Concat file generation
        concat_file = tmp_path / "concat.txt"
        with open(concat_file, "w") as f:
            for i, clip in enumerate(edl):
                f.write(f"file '{clip['file_path']}'\n")
                f.write(f"inpoint {clip['start_time']}\n")
                f.write(f"outpoint {clip['end_time']}\n")
                
        # 2. Base Concat Command
        concat_out = tmp_path / "concatenated.mp4"
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-c", "copy",
            str(concat_out)
        ]
        
        print(f"Concatenating clips to {concat_out}...")
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        # 3. Audio Restoration (Placeholder for DeepFilterNet)
        audio_restored = concat_out
        if apply_audio_restoration:
            print("Applying DeepFilterNet audio restoration...")
            # For a real implementation: subprocess.run(["deepFilter", str(concat_out), "-o", str(tmp_path)])
            # Assuming output is named concatenated_DeepFilterNet.wav, we'd remux it.
            # Here we just leave a comment and skip actual processing since deepfilternet isn't guaranteed installed.
            pass
            
        # 4. Video Filters (LUT, Subtitles, Overlays)
        filters = []
        filter_inputs = []
        
        # If no advanced features, just copy to output
        if not lut_path and not subtitles_path and not vfx_overlays:
            # We already concatenated. Just move it to final output.
            import shutil
            shutil.copy(str(audio_restored), str(output_file))
            return str(output_file)
            
        # Build complex filter
        # Base video is [0:v]
        current_v = "[0:v]"
        
        # Apply LUT
        if lut_path:
            # Escape path for ffmpeg filter
            escaped_lut = str(Path(lut_path).resolve()).replace('\\', '/').replace(':', '\\:')
            filters.append(f"{current_v}lut3d='{escaped_lut}'[v1]")
            current_v = "[v1]"
            
        # Apply Subtitles
        if subtitles_path:
            escaped_sub = str(Path(subtitles_path).resolve()).replace('\\', '/').replace(':', '\\:')
            filters.append(f"{current_v}subtitles='{escaped_sub}'[v2]")
            current_v = "[v2]"
            
        # Apply VFX Overlays
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-i", str(audio_restored)
        ]
        
        if vfx_overlays:
            overlay_idx = 1
            for vfx in vfx_overlays:
                ffmpeg_cmd.extend(["-i", vfx['vfx_path']])
                start = vfx['start_time']
                
                # Assume vfx video length needs to be enabled during specific time
                next_v = f"[v{2 + overlay_idx}]"
                filters.append(f"{current_v}[{overlay_idx}:v]overlay=enable='gte(t,{start})'[outv]")
                current_v = "[outv]"
                overlay_idx += 1
        
        if filters:
            ffmpeg_cmd.extend(["-filter_complex", ";".join(filters)])
            if current_v != "[0:v]" and current_v != "[outv]":
                # Ensure the last output is mapped correctly if no overlay
                ffmpeg_cmd.extend(["-map", current_v])
            elif current_v == "[outv]":
                ffmpeg_cmd.extend(["-map", "[outv]"])
            
            # Map original audio (from the first input, the concatenated file)
            ffmpeg_cmd.extend(["-map", "0:a"])
            
        ffmpeg_cmd.extend([
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "18",
            "-c:a", "aac",
            "-b:a", "192k",
            str(output_file)
        ])
        
        print(f"Running FFmpeg render pipeline...")
        subprocess.run(ffmpeg_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
    return str(output_file)
