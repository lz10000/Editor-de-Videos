"""
Cenas 3 e 4 do projeto gravidade_invertida_quantica em Manim (1080x1920, 30fps).
Regra de editabilidade: SEM hooks, SEM pilulas, SEM barra de progresso e SEM legendas embutidas.
Paleta: fundo #0B1020, verde #22C55E, ciano #38BDF8, amarelo #FACC15, vermelho suave #F43F5E.
"""

from __future__ import annotations

import numpy as np
from manim import (
    BLUE,
    DOWN,
    LEFT,
    ORIGIN,
    RIGHT,
    UP,
    Arrow,
    Circle,
    Create,
    DashedLine,
    Dot,
    FadeIn,
    FadeOut,
    FunctionGraph,
    GrowArrow,
    Indicate,
    Line,
    RoundedRectangle,
    Scene,
    Text,
    VGroup,
    Write,
    config,
)

BG = "#0B1020"
GREEN = "#22C55E"
CYAN = "#38BDF8"
YELLOW = "#FACC15"
RED = "#F43F5E"
WHITE = "#F8FAFC"
MUTED = "#94A3B8"

config.pixel_width = 1080
config.pixel_height = 1920
config.frame_width = 9.0
config.frame_height = 16.0
config.frame_rate = 30
config.background_color = BG


class Cena3Superposicao(Scene):
    """Duracao alvo: ~9.76s (14.74s -> 24.49s)."""

    def construct(self):
        # Grade espacial sutil no centro (respeitando margem superior/inferior para T1 e legendas)
        grid_lines = VGroup()
        for x in np.linspace(-3.6, 3.6, 7):
            grid_lines.add(Line([x, -3.5, 0], [x, 3.5, 0], stroke_width=1, color=CYAN, stroke_opacity=0.10))
        for y in np.linspace(-3.0, 3.0, 7):
            grid_lines.add(Line([-3.8, y, 0], [3.8, y, 0], stroke_width=1, color=CYAN, stroke_opacity=0.10))
        self.add(grid_lines)

        # Objeto fixo a direita
        obj_pos = RIGHT * 2.55
        obj_glow = Circle(radius=0.82, color=YELLOW, fill_color=YELLOW, fill_opacity=0.14, stroke_width=0).move_to(obj_pos)
        obj_body = Circle(radius=0.52, color=YELLOW, fill_color="#1E293B", fill_opacity=0.95, stroke_width=5).move_to(obj_pos)
        obj_lbl = Text("Objeto", font="Arial", weight="BOLD", font_size=26, color=YELLOW).next_to(obj_body, DOWN, buff=0.30)
        obj_group = VGroup(obj_glow, obj_body, obj_lbl)

        # Massa em superposicao (Estado A mais perto, Estado B mais longe)
        pos_a = LEFT * 0.55 + UP * 1.35
        pos_b = LEFT * 2.65 + DOWN * 1.35

        mass_a_glow = Circle(radius=0.95, color=CYAN, fill_color=CYAN, fill_opacity=0.16, stroke_width=0).move_to(pos_a)
        mass_a = Circle(radius=0.58, color=CYAN, fill_color=CYAN, fill_opacity=0.35, stroke_width=4).move_to(pos_a)
        lbl_a = Text("Estado A\n(mais perto)", font="Arial", font_size=22, color=CYAN, line_spacing=0.9).next_to(mass_a, UP, buff=0.22)
        group_a = VGroup(mass_a_glow, mass_a, lbl_a)

        mass_b_glow = Circle(radius=0.95, color=GREEN, fill_color=GREEN, fill_opacity=0.14, stroke_width=0).move_to(pos_b)
        mass_b = Circle(radius=0.58, color=GREEN, fill_color=GREEN, fill_opacity=0.28, stroke_width=4).move_to(pos_b)
        lbl_b = Text("Estado B\n(mais longe)", font="Arial", font_size=22, color=GREEN, line_spacing=0.9).next_to(mass_b, DOWN, buff=0.22)
        group_b = VGroup(mass_b_glow, mass_b, lbl_b)

        # Linha tracejada conectando os dois estados em superposicao
        link = DashedLine(pos_a, pos_b, color=WHITE, stroke_opacity=0.45, dash_length=0.16)
        super_lbl = Text("Superposição: Estado A + B", font="Arial", weight="BOLD", font_size=24, color=WHITE).move_to(LEFT * 1.4 + UP * 3.35)

        # Duas setas de atracao puxando o objeto (forca maior de A, forca menor de B)
        arr_a = Arrow(
            start=obj_pos + LEFT * 0.62 + UP * 0.22,
            end=pos_a + RIGHT * 0.72 + DOWN * 0.12,
            color=CYAN,
            stroke_width=8,
            max_tip_length_to_length_ratio=0.18,
            buff=0,
        )
        fa_lbl = Text("F1 maior", font="Arial", weight="BOLD", font_size=24, color=CYAN).next_to(arr_a, UP, buff=0.12)

        arr_b = Arrow(
            start=obj_pos + LEFT * 0.62 + DOWN * 0.22,
            end=obj_pos + LEFT * 2.55 + DOWN * 0.72,
            color=GREEN,
            stroke_width=5,
            max_tip_length_to_length_ratio=0.22,
            buff=0,
        )
        fb_lbl = Text("F2 menor", font="Arial", weight="BOLD", font_size=22, color=GREEN).next_to(arr_b, DOWN, buff=0.16)

        # Timeline de animacao (~9.76s)
        self.play(FadeIn(obj_group, scale=0.85), run_time=1.0)
        self.play(FadeIn(group_a, scale=0.8), FadeIn(group_b, scale=0.8), Create(link), run_time=1.4)
        self.play(Write(super_lbl), run_time=0.9)
        self.play(GrowArrow(arr_a), FadeIn(fa_lbl), run_time=1.2)
        self.play(GrowArrow(arr_b), FadeIn(fb_lbl), run_time=1.2)
        # Pulsacao suave das duas forcas atrativas
        self.play(Indicate(arr_a, color=WHITE, scale_factor=1.08), Indicate(mass_a, color=CYAN, scale_factor=1.12), run_time=1.3)
        self.play(Indicate(arr_b, color=WHITE, scale_factor=1.08), Indicate(mass_b, color=GREEN, scale_factor=1.12), run_time=1.3)
        self.wait(1.46)


class Cena4Interferencia(Scene):
    """Duracao alvo: ~10.84s (24.49s -> 35.33s)."""

    def construct(self):
        # Duas ondas quanticas de interacao entrando em interferencia
        wave1 = FunctionGraph(lambda x: 0.75 * np.sin(2.4 * x) + 1.65, x_range=[-3.5, 3.5], color=CYAN, stroke_width=5)
        wave2 = FunctionGraph(lambda x: 0.55 * np.sin(2.4 * x + 2.3) + 1.65, x_range=[-3.5, 3.5], color=GREEN, stroke_width=5)
        wave_sum = FunctionGraph(
            lambda x: (0.75 * np.sin(2.4 * x) + 0.55 * np.sin(2.4 * x + 2.3)) + 1.65,
            x_range=[-3.5, 3.5],
            color=YELLOW,
            stroke_width=7,
        )
        lbl_int = Text("Interferência Quântica", font="Arial", weight="BOLD", font_size=28, color=YELLOW).move_to(UP * 3.15)

        # Caixa de Medicao / Colapso
        meas_box = RoundedRectangle(corner_radius=0.25, width=3.8, height=1.05, color=CYAN, fill_color="#111C33", fill_opacity=0.95, stroke_width=4).move_to(UP * 0.05)
        meas_txt = Text("MEDIÇÃO (Seleção)", font="Arial", weight="BOLD", font_size=26, color=WHITE).move_to(meas_box.get_center())
        meas_group = VGroup(meas_box, meas_txt)

        # Resultado: Massa a esquerda + Objeto a direita sendo EMPURRADO para fora (repulsao)
        mass_pos = LEFT * 2.15 + DOWN * 2.15
        obj_pos = RIGHT * 0.45 + DOWN * 2.15

        mass_c = Circle(radius=0.55, color=CYAN, fill_color=CYAN, fill_opacity=0.35, stroke_width=4).move_to(mass_pos)
        mass_l = Text("Massa", font="Arial", font_size=22, color=CYAN).next_to(mass_c, DOWN, buff=0.22)

        obj_c = Circle(radius=0.45, color=YELLOW, fill_color="#1E293B", fill_opacity=0.95, stroke_width=5).move_to(obj_pos)
        obj_l = Text("Objeto", font="Arial", font_size=22, color=YELLOW).next_to(obj_c, DOWN, buff=0.22)

        # Seta resultante vermelha/verde empurrando para a direita (repulsao!)
        rep_arrow = Arrow(
            start=obj_pos + RIGHT * 0.55,
            end=RIGHT * 3.55 + DOWN * 2.15,
            color=RED,
            stroke_width=11,
            max_tip_length_to_length_ratio=0.22,
            buff=0,
        )
        rep_lbl = Text("REPULSÃO EFETIVA", font="Arial", weight="BOLD", font_size=26, color=RED).next_to(rep_arrow, UP, buff=0.24)
        rep_sub = Text("empurra para longe →", font="Arial", font_size=22, color=GREEN).next_to(rep_arrow, DOWN, buff=0.22)

        # Timeline (~10.84s)
        self.play(Create(wave1), Create(wave2), Write(lbl_int), run_time=1.8)
        self.play(Create(wave_sum), wave1.animate.set_stroke(opacity=0.35), wave2.animate.set_stroke(opacity=0.35), run_time=1.4)
        self.play(FadeIn(meas_group, scale=0.85), run_time=1.0)
        self.play(Indicate(meas_box, color=YELLOW, scale_factor=1.08), run_time=1.0)
        self.play(FadeIn(mass_c), FadeIn(mass_l), FadeIn(obj_c), FadeIn(obj_l), run_time=1.0)
        self.play(GrowArrow(rep_arrow), Write(rep_lbl), FadeIn(rep_sub), run_time=1.4)
        # Objeto desliza levemente para a direita sob efeito da repulsao
        self.play(
            obj_c.animate.shift(RIGHT * 0.65),
            obj_l.animate.shift(RIGHT * 0.65),
            Indicate(rep_arrow, color=GREEN, scale_factor=1.08),
            run_time=1.6,
        )
        self.wait(1.64)
