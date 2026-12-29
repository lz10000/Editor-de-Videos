"""
Cenas 2 e 4 do projeto qr_code_recuperacao em Manim (1080x1920, 30fps).
SEM hooks, SEM pilulas, SEM barra de progresso e SEM legendas embutidas.
Paleta: fundo #0B1020, verde #22C55E, ciano #38BDF8, amarelo #FACC15, vermelho #EF4444.
"""

from __future__ import annotations

from manim import (
    DOWN,
    LEFT,
    ORIGIN,
    RIGHT,
    UP,
    Arrow,
    Create,
    FadeIn,
    GrowArrow,
    Indicate,
    RoundedRectangle,
    Scene,
    Square,
    Text,
    VGroup,
    Write,
    config,
)

BG = "#0B1020"
GREEN = "#22C55E"
CYAN = "#38BDF8"
YELLOW = "#FACC15"
RED = "#EF4444"
WHITE = "#F8FAFC"
DARK_CELL = "#0F172A"

config.pixel_width = 1080
config.pixel_height = 1920
config.frame_width = 9.0
config.frame_height = 16.0
config.frame_rate = 30
config.background_color = BG


class Cena2Bits(Scene):
    """Duracao alvo: ~7.57s (5.89s -> 13.46s)."""

    def construct(self):
        pattern = [
            [1, 0, 1, 1, 0],
            [0, 1, 0, 1, 1],
            [1, 1, 0, 0, 1],
            [0, 1, 1, 0, 0],
            [1, 0, 1, 0, 1],
        ]
        cell_size = 1.02
        grid = VGroup()
        bit_labels = VGroup()

        for r in range(5):
            for c in range(5):
                val = pattern[r][c]
                sq = Square(
                    side_length=cell_size,
                    fill_color=DARK_CELL if val == 1 else WHITE,
                    fill_opacity=1.0,
                    stroke_color=CYAN if val == 1 else "#CBD5E1",
                    stroke_width=3,
                )
                sq.move_to([(c - 2) * (cell_size + 0.08), (2 - r) * (cell_size + 0.08) + 1.15, 0])
                grid.add(sq)

                lbl = Text(
                    str(val),
                    font="Arial",
                    weight="BOLD",
                    font_size=34,
                    color=CYAN if val == 1 else "#0F172A",
                ).move_to(sq.get_center())
                bit_labels.add(lbl)

        # Caixa binaria luminosa abaixo da grade
        bin_box = RoundedRectangle(
            corner_radius=0.22,
            width=7.4,
            height=1.25,
            color=CYAN,
            fill_color="#111C33",
            fill_opacity=0.95,
            stroke_width=4,
        ).move_to(DOWN * 2.55)
        bin_txt = Text("1 0 1 1 0  0 1 0 1 1  1 1 0 0 1", font="Consolas", weight="BOLD", font_size=28, color=GREEN).move_to(bin_box.get_center())
        bin_caption = Text("Mensagem em bits (0 e 1)", font="Arial", weight="BOLD", font_size=24, color=YELLOW).next_to(bin_box, DOWN, buff=0.26)

        # Timeline (~7.57s)
        self.play(FadeIn(grid, scale=0.82), run_time=1.2)
        self.play(grid.animate.scale(1.06), run_time=0.8)
        self.play(FadeIn(bit_labels, lag_ratio=0.05), run_time=1.8)
        self.play(Create(bin_box), Write(bin_txt), run_time=1.4)
        self.play(FadeIn(bin_caption), Indicate(bin_txt, color=WHITE, scale_factor=1.05), run_time=1.2)
        self.wait(1.17)


class Cena4ReedSolomon(Scene):
    """Duracao alvo: ~10.52s (20.34s -> 30.86s)."""

    def construct(self):
        # Grade 4x4: 2 linhas superiores = Dados (azul ciano), 2 linhas inferiores = Reed-Solomon (amarelo)
        cell_size = 1.15
        gap = 0.14
        data_blocks = VGroup()
        rs_blocks = VGroup()

        for r in range(4):
            for c in range(4):
                is_data = r < 2
                sq = RoundedRectangle(
                    corner_radius=0.14,
                    width=cell_size,
                    height=cell_size,
                    fill_color=CYAN if is_data else YELLOW,
                    fill_opacity=0.25,
                    stroke_color=CYAN if is_data else YELLOW,
                    stroke_width=4,
                )
                sq.move_to([(c - 1.5) * (cell_size + gap), (1.5 - r) * (cell_size + gap) + 0.35, 0])
                code_lbl = Text(
                    f"D{r*4+c+1}" if is_data else f"R{(r-2)*4+c+1}",
                    font="Arial",
                    weight="BOLD",
                    font_size=26,
                    color=CYAN if is_data else YELLOW,
                ).move_to(sq.get_center())
                grp = VGroup(sq, code_lbl)
                if is_data:
                    data_blocks.add(grp)
                else:
                    rs_blocks.add(grp)

        leg_data = Text("Blocos de DADOS", font="Arial", weight="BOLD", font_size=26, color=CYAN).move_to(UP * 3.25)
        leg_rs = Text("Correção REED-SOLOMON", font="Arial", weight="BOLD", font_size=26, color=YELLOW).move_to(DOWN * 2.55)

        # Bloco D6 (indice 5) sera apagado em vermelho
        damaged = data_blocks[5]
        dmg_pos = damaged.get_center()
        x_mark = Text("X", font="Arial", weight="BOLD", font_size=48, color=RED).move_to(dmg_pos)

        # Setas saindo dos blocos amarelos R2 e R6 reconstruindo o bloco perdido
        arr1 = Arrow(start=rs_blocks[1].get_top(), end=damaged.get_bottom() + LEFT * 0.15, color=GREEN, stroke_width=7, buff=0.08)
        arr2 = Arrow(start=rs_blocks[2].get_top(), end=damaged.get_bottom() + RIGHT * 0.15, color=GREEN, stroke_width=7, buff=0.08)
        ok_lbl = Text("Dado reconstruído!", font="Arial", weight="BOLD", font_size=28, color=GREEN).move_to(DOWN * 3.25)

        # Timeline (~10.52s)
        self.play(FadeIn(data_blocks, lag_ratio=0.06), Write(leg_data), run_time=1.6)
        self.play(FadeIn(rs_blocks, lag_ratio=0.06), Write(leg_rs), run_time=1.6)
        # Apaga bloco D6 em vermelho
        self.play(
            damaged[0].animate.set_fill(RED, opacity=0.45).set_stroke(RED, width=5),
            damaged[1].animate.set_opacity(0.15),
            FadeIn(x_mark, scale=1.4),
            run_time=1.2,
        )
        self.play(Indicate(damaged[0], color=RED, scale_factor=1.12), run_time=0.9)
        # Setas dos blocos Reed-Solomon reconstroem o dado
        self.play(GrowArrow(arr1), GrowArrow(arr2), Indicate(rs_blocks[1][0], color=WHITE), Indicate(rs_blocks[2][0], color=WHITE), run_time=1.5)
        self.play(
            x_mark.animate.set_opacity(0),
            damaged[0].animate.set_fill(GREEN, opacity=0.45).set_stroke(GREEN, width=5),
            damaged[1].animate.set_opacity(1.0).set_color(WHITE),
            Write(ok_lbl),
            run_time=1.5,
        )
        self.wait(2.22)
