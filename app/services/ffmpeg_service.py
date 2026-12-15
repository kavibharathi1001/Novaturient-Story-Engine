from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path


class FFmpegError(RuntimeError):
    """Raised when an FFmpeg operation fails."""


class FFmpegService:
    def __init__(
        self,
        ffmpeg_path: str | None = None,
        ffprobe_path: str | None = None,
    ) -> None:
        self.ffmpeg = self._resolve_executable(
            ffmpeg_path,
            "ffmpeg.exe",
        )
        self.ffprobe = self._resolve_executable(
            ffprobe_path,
            "ffprobe.exe",
        )

    @classmethod
    def resolve_ffprobe(
        cls,
        explicit_path: str | None = None,
    ) -> str:
        """Resolve the ffprobe executable path using PATH or bundled tools."""
        return cls._resolve_executable(
            explicit_path,
            "ffprobe.exe",
        )

    @staticmethod
    def _resolve_executable(
        explicit_path: str | None,
        executable_name: str,
    ) -> str:
        # 1. Explicit path supplied by caller.
        if explicit_path:
            path = Path(explicit_path)
            if path.exists():
                return str(path.resolve())

        # 2. Normal system PATH.
        system_path = shutil.which(executable_name)
        if not system_path and executable_name.endswith(".exe"):
            system_path = shutil.which(executable_name[:-4])

        if system_path:
            return system_path

        # 3. Project-bundled FFmpeg.
        project_root = Path(__file__).resolve().parents[2]
        ffmpeg_root = project_root / "tools" / "ffmpeg"

        names_to_check = [executable_name]
        if executable_name.endswith(".exe"):
            names_to_check.append(executable_name[:-4])

        candidates = []
        extracted_root = ffmpeg_root / "extracted"

        for name in names_to_check:
            candidates.append(ffmpeg_root / "bin" / name)
            if extracted_root.exists():
                candidates.extend(
                    extracted_root.glob(f"*/bin/{name}")
                )

        for candidate in candidates:
            if candidate.is_file():
                return str(candidate.resolve())

        raise FileNotFoundError(
            f"{executable_name} was not found. "
            "Install FFmpeg, add it to PATH, or place the "
            f"FFmpeg distribution under: {ffmpeg_root}"
        )

    def run(
        self,
        args: list[str],
        *,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        command = [self.ffmpeg, "-y", *args]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
        )

        if check and result.returncode != 0:
            raise FFmpegError(
                "FFmpeg command failed.\n\n"
                f"Command: {' '.join(command)}\n\n"
                f"STDOUT:\n{result.stdout}\n\n"
                f"STDERR:\n{result.stderr}"
            )

        return result

    def probe_duration(
        self,
        file_path: str | Path,
    ) -> float:
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(
                f"Media file not found: {path}"
            )

        command = [
            self.ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            raise FFmpegError(
                f"FFprobe failed for: {path}\n"
                f"{result.stderr}"
            )

        try:
            return float(result.stdout.strip())
        except ValueError as exc:
            raise FFmpegError(
                "Invalid duration returned by FFprobe: "
                f"{result.stdout!r}"
            ) from exc

    def image_with_audio(
        self,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        *,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
    ) -> str:
        image = Path(image_path)
        audio = Path(audio_path)
        output = Path(output_path)

        if not image.exists():
            raise FileNotFoundError(
                f"Image file not found: {image}"
            )

        if not audio.exists():
            raise FileNotFoundError(
                f"Audio file not found: {audio}"
            )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        duration = self.probe_duration(audio)

        self.run(
            [
                "-loop",
                "1",
                "-i",
                str(image),
                "-i",
                str(audio),
                "-t",
                f"{duration:.3f}",
                "-vf",
                (
                    f"scale={width}:{height}:"
                    "force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
                ),
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-shortest",
                str(output),
            ]
        )

        if not output.exists():
            raise FFmpegError(
                "FFmpeg completed but output was not created: "
                f"{output}"
            )

        if output.stat().st_size == 0:
            raise FFmpegError(
                f"FFmpeg created an empty output: {output}"
            )

        return str(output)

    @staticmethod
    def build_zoompan_filter(
        camera_direction: str,
        *,
        duration_seconds: float,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
    ) -> str:
        """Build a lightweight deterministic FFmpeg zoompan filter string."""
        total_frames = max(1, int(math.ceil(max(0.1, duration_seconds) * fps)))
        direction = (camera_direction or "").strip().lower()

        if "pan left" in direction:
            zoom_expr = "1.12"
            x_expr = f"max(0,(iw-iw/zoom)*(1-on/{total_frames}))"
            y_expr = "ih/2-(ih/zoom/2)"
        elif "pan right" in direction:
            zoom_expr = "1.12"
            x_expr = f"min(iw-iw/zoom,(iw-iw/zoom)*(on/{total_frames}))"
            y_expr = "ih/2-(ih/zoom/2)"
        elif "zoom out" in direction or "wide" in direction:
            zoom_expr = "if(lte(zoom,1.0),1.18,max(1.0,zoom-0.0012))"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"
        elif "zoom in" in direction or "close" in direction:
            zoom_expr = "min(zoom+0.0012,1.18)"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"
        else:
            # Default slow subtle push-in.
            zoom_expr = "min(zoom+0.0008,1.12)"
            x_expr = "iw/2-(iw/zoom/2)"
            y_expr = "ih/2-(ih/zoom/2)"

        return (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
            f"zoompan=z='{zoom_expr}':x='{x_expr}':y='{y_expr}'"
            f":d={total_frames}:s={width}x{height}:fps={fps}"
        )

    def image_with_motion_and_audio(
        self,
        image_path: str | Path,
        audio_path: str | Path,
        output_path: str | Path,
        *,
        camera_direction: str = "",
        duration_seconds: float | None = None,
        width: int = 1920,
        height: int = 1080,
        fps: int = 24,
    ) -> str:
        """Render a Ken Burns / zoompan animated MP4 synced to audio duration."""
        image = Path(image_path)
        audio = Path(audio_path)
        output = Path(output_path)

        if not image.exists():
            raise FileNotFoundError(
                f"Image file not found: {image}"
            )

        if not audio.exists():
            raise FileNotFoundError(
                f"Audio file not found: {audio}"
            )

        output.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        duration = (
            float(duration_seconds)
            if duration_seconds is not None and duration_seconds > 0
            else self.probe_duration(audio)
        )

        vf_filter = self.build_zoompan_filter(
            camera_direction,
            duration_seconds=duration,
            width=width,
            height=height,
            fps=fps,
        )

        self.run(
            [
                "-i",
                str(image),
                "-i",
                str(audio),
                "-t",
                f"{duration:.3f}",
                "-vf",
                vf_filter,
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-shortest",
                str(output),
            ]
        )

        if not output.exists():
            raise FFmpegError(
                "FFmpeg motion render completed but output was not created: "
                f"{output}"
            )

        if output.stat().st_size == 0:
            raise FFmpegError(
                f"FFmpeg created an empty motion output: {output}"
            )

        return str(output)
    
    def concat_videos(
        self,
        video_paths: list[str | Path],
        output_path: str | Path,
    ) -> str:
        """Concatenate compatible video files into one MP4."""

        if not video_paths:
            raise ValueError(
                "At least one video is required for concatenation."
            )

        normalized_paths = [
            Path(path).resolve()
            for path in video_paths
        ]

        for path in normalized_paths:
            if not path.is_file():
                raise FileNotFoundError(
                    f"Video file not found: {path}"
                )

        output = Path(output_path).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)

        # Prevent accidentally overwriting an input video.
        if output in normalized_paths:
            raise ValueError(
                "Output path must not match an input video."
            )

        concat_file = output.parent / (
            f"{output.stem}_concat.txt"
        )

        try:
            lines = []

            for path in normalized_paths:
                # Escape characters used by FFmpeg's concat demuxer.
                escaped_path = (
                    path.as_posix()
                    .replace("'", r"'\''")
                )
                lines.append(f"file '{escaped_path}'")

            concat_file.write_text(
                "\n".join(lines) + "\n",
                encoding="utf-8",
            )

            self.run(
                [
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_file),
                    "-c",
                    "copy",
                    "-movflags",
                    "+faststart",
                    str(output),
                ]
            )

        finally:
            if concat_file.exists():
                concat_file.unlink()

        if not output.is_file():
            raise FFmpegError(
                f"Concatenation output was not created: {output}"
            )

        if output.stat().st_size == 0:
            raise FFmpegError(
                f"Concatenation output is empty: {output}"
            )

        return str(output)

    @staticmethod
    def map_transition_name(transition: str | None) -> str:
        """Map screenplay transition descriptions to valid FFmpeg xfade names."""
        text = (transition or "").strip().lower()
        if "dissolve" in text:
            return "dissolve"
        if "wipe" in text:
            return "wipeleft"
        if "slide" in text:
            return "slideleft"
        if "fade" in text:
            return "fade"
        return "fade"

    @staticmethod
    def build_xfade_filter_complex(
        durations: list[float],
        transitions: list[str],
        transition_duration: float = 0.5,
    ) -> tuple[str, str, str]:
        """
        Build chained FFmpeg xfade (video) and acrossfade (audio) filtergraph.

        Returns (filter_complex, video_output_pad, audio_output_pad).
        """
        if len(durations) < 2:
            raise ValueError(
                "At least two clip durations are required for xfade."
            )
        if transition_duration <= 0:
            raise ValueError("transition_duration must be positive.")

        video_filters: list[str] = []
        audio_filters: list[str] = []

        cumulative = float(durations[0])
        count = len(durations)

        for idx in range(1, count):
            offset = max(0.0, round(cumulative - transition_duration, 4))
            raw_transition = (
                transitions[idx - 1]
                if idx - 1 < len(transitions)
                else "fade"
            )
            xfade_name = FFmpegService.map_transition_name(raw_transition)

            v_left = "[0:v]" if idx == 1 else f"[vx{idx - 1}]"
            v_right = f"[{idx}:v]"
            v_out = "[vout]" if idx == count - 1 else f"[vx{idx}]"
            video_filters.append(
                f"{v_left}{v_right}xfade=transition={xfade_name}"
                f":duration={transition_duration:.3f}:offset={offset:.3f}{v_out}"
            )

            a_left = "[0:a]" if idx == 1 else f"[ax{idx - 1}]"
            a_right = f"[{idx}:a]"
            a_out = "[aout]" if idx == count - 1 else f"[ax{idx}]"
            audio_filters.append(
                f"{a_left}{a_right}acrossfade=d={transition_duration:.3f}{a_out}"
            )

            cumulative = cumulative + float(durations[idx]) - transition_duration

        filter_complex = ";".join(video_filters + audio_filters)
        return filter_complex, "[vout]", "[aout]"

    def concat_videos_with_xfade(
        self,
        video_paths: list[str | Path],
        durations: list[float],
        transitions: list[str],
        output_path: str | Path,
        transition_duration: float = 0.5,
    ) -> Path:
        """
        Join scene MP4 clips using xfade/acrossfade transitions.

        Falls back safely to concat_videos() when fewer than 2 clips are
        provided or any clip is shorter than 2 * transition_duration.
        """
        if (
            len(video_paths) < 2
            or transition_duration <= 0
            or len(durations) != len(video_paths)
            or any(float(d) < 2.0 * transition_duration for d in durations)
        ):
            return Path(self.concat_videos(video_paths, output_path))

        normalized_paths = [Path(path).resolve() for path in video_paths]
        for path in normalized_paths:
            if not path.is_file():
                raise FileNotFoundError(f"Video file not found: {path}")

        output = Path(output_path).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)

        filter_complex, v_out, a_out = self.build_xfade_filter_complex(
            durations=durations,
            transitions=transitions,
            transition_duration=transition_duration,
        )

        args: list[str] = []
        for path in normalized_paths:
            args.extend(["-i", str(path)])

        args.extend(
            [
                "-filter_complex",
                filter_complex,
                "-map",
                v_out,
                "-map",
                a_out,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(output),
            ]
        )

        self.run(args)

        if not output.is_file() or output.stat().st_size == 0:
            raise FFmpegError(
                f"xfade concatenation failed to create output: {output}"
            )

        return output

    @staticmethod
    def build_scene_audio_mix_filter(
        *,
        dialogue_count: int,
        has_background_music: bool,
        music_volume: float = 0.14,
    ) -> tuple[str, str]:
        """Build FFmpeg audio filtergraph for speech concat + ducked BGM."""
        speech_count = 1 + max(0, dialogue_count)
        filters: list[str] = []

        if speech_count > 1:
            pads = "".join(f"[{idx}:a]" for idx in range(speech_count))
            filters.append(
                f"{pads}concat=n={speech_count}:v=0:a=1[speech_raw]"
            )
        else:
            filters.append("[0:a]anull[speech_raw]")

        if has_background_music:
            music_idx = speech_count
            filters.append(
                f"[{music_idx}:a]volume={music_volume:.3f}[bgm]"
            )
            filters.append("[speech_raw]asplit=2[speech_sc][speech_mix]")
            filters.append(
                "[bgm][speech_sc]sidechaincompress="
                "threshold=0.02:ratio=6:attack=20:release=250[bgm_ducked]"
            )
            filters.append(
                "[speech_mix][bgm_ducked]amix=inputs=2:duration=first:"
                "dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
            )
        else:
            filters.append(
                "[speech_raw]loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
            )

        return ";".join(filters), "[aout]"

    def mix_scene_audio(
        self,
        narration_path: Path,
        dialogue_paths: list[Path],
        background_music_path: Path | None,
        output_path: Path,
        music_volume: float = 0.14,
    ) -> Path:
        """
        Mix scene narration, optional dialogue clips, and ducked BGM.

        Returns narration_path directly when no dialogue or BGM is supplied.
        """
        narration = Path(narration_path)
        if not narration.is_file():
            raise FileNotFoundError(
                f"Narration audio file not found: {narration}"
            )

        valid_dialogues = [
            Path(path) for path in dialogue_paths if Path(path).is_file()
        ]
        bgm = (
            Path(background_music_path)
            if background_music_path is not None
            and Path(background_music_path).is_file()
            else None
        )

        if not valid_dialogues and bgm is None:
            return narration

        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        filter_complex, a_out = self.build_scene_audio_mix_filter(
            dialogue_count=len(valid_dialogues),
            has_background_music=bgm is not None,
            music_volume=music_volume,
        )

        args: list[str] = ["-i", str(narration)]
        for dialogue_path in valid_dialogues:
            args.extend(["-i", str(dialogue_path)])

        if bgm is not None:
            args.extend(["-stream_loop", "-1", "-i", str(bgm)])

        codec_args = (
            ["-c:a", "pcm_s16le"]
            if dest.suffix.lower() == ".wav"
            else ["-c:a", "aac", "-b:a", "192k"]
        )

        args.extend(
            [
                "-filter_complex",
                filter_complex,
                "-map",
                a_out,
                *codec_args,
                str(dest),
            ]
        )

        self.run(args)

        if not dest.is_file() or dest.stat().st_size == 0:
            raise FFmpegError(
                f"Audio mixing failed to create output: {dest}"
            )

        return dest


    