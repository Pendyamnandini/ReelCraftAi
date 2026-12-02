from typing import Literal

from pydantic import BaseModel, Field, field_validator

Ratio = Literal["9:16", "1:1", "16:9"]
Caption = Literal["bold", "minimal", "highlight", "karaoke", "off"]
CaptionFont = Literal["Arial", "DejaVu Sans", "Georgia", "Nirmala UI", "Noto Sans Devanagari", "Noto Sans Telugu"]
Animation = Literal["none", "zoom-in", "zoom-out", "pan"]
Transition = Literal["cut", "fade", "crossfade", "slide"]


class Scene(BaseModel):
    duration: float = Field(default=3, ge=0.5, le=120)
    script: str = Field(default="", max_length=2000)
    visual: str = Field(default="", max_length=500)
    media: str = Field(default="", max_length=64)
    caption: str = Field(default="", max_length=1000)
    animation: Animation = "zoom-in"
    transition: Transition = "cut"
    audio: str = Field(default="Narrate over background track", max_length=500)
    trim: float = Field(default=0, ge=0, le=7200)


class Project(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    prompt: str = Field(default="", max_length=4000)
    duration: float = Field(default=15, ge=1, le=180)
    ratio: Ratio = "9:16"
    caption_style: Caption = "bold"
    caption_position: Literal["top", "center", "bottom"] = "bottom"
    caption_size: int = Field(default=54, ge=18, le=150)
    caption_font: CaptionFont = "Arial"
    caption_color: str = Field(default="#ffffff", pattern=r"^#[0-9a-fA-F]{6}$")
    style: str = ""
    voice: str = ""
    narration: str = ""
    music_media: str = ""
    music: bool = True
    animations: bool = True
    music_volume: float = Field(default=.22, ge=0, le=1)
    voice_volume: float = Field(default=1, ge=0, le=2)
    media: list[str] = Field(default_factory=list, max_length=100)
    scenes: list[Scene] = Field(default_factory=list, max_length=60)

    @field_validator("scenes")
    @classmethod
    def limit_total(cls, scenes):
        if sum(scene.duration for scene in scenes) > 180:
            raise ValueError("Storyboard must be at most 180 seconds")
        return scenes


class Style(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    ratio: Ratio = "9:16"
    target_duration: float = Field(default=15, ge=1, le=180)
    palette: list[str] = Field(default_factory=lambda: ["#221741", "#a68aff", "#55d9c8"], min_length=2, max_length=8)
    typography: str = "Default sans serif"
    caption_style: Caption = "bold"
    caption_position: Literal["top", "center", "bottom"] = "bottom"
    caption_font: CaptionFont = "Arial"
    average_scene_duration: float = Field(default=3, ge=.5, le=120)
    transition: Transition = "cut"
    animation: Animation = "zoom-in"
    pace: str = "moderate"
    audio: dict = Field(default_factory=dict)
    intro: str = ""
    outro: str = ""
    measured: list[dict] = Field(default_factory=list)
    confidence: dict[str, float | None] = Field(default_factory=dict)

    @field_validator("palette")
    @classmethod
    def colors(cls, palette):
        import re
        if any(not re.fullmatch(r"#[0-9a-fA-F]{6}", color) for color in palette):
            raise ValueError("Palette entries must be six-digit hex colors")
        return palette
