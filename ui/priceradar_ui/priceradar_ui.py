"""PriceRadar dashboard, written entirely in Python with Reflex."""

from __future__ import annotations

import reflex as rx

from priceradar_ui.state import RULE_KINDS, ProductCard, Rule, State

CARD = {
    "border": f"1px solid {rx.color('gray', 5)}",
    "border_radius": "var(--radius-4)",
    "background": rx.color("gray", 1),
    "padding": "1.1em 1.25em",
}


# ---------------------------------------------------------------- header
def header() -> rx.Component:
    return rx.hstack(
        rx.hstack(
            rx.center(
                rx.icon("radar", size=22, color="white"),
                width="38px",
                height="38px",
                border_radius="var(--radius-3)",
                background=f"linear-gradient(135deg, {rx.color('accent', 9)}, {rx.color('cyan', 9)})",
            ),
            rx.vstack(
                rx.heading("PriceRadar", size="5", weight="bold"),
                rx.text(
                    "Цены, прогноз и момент для покупки",
                    size="1",
                    color_scheme="gray",
                    display=rx.breakpoints(initial="none", sm="block"),
                ),
                spacing="0",
            ),
            align="center",
            spacing="3",
        ),
        rx.spacer(),
        rx.button(
            rx.cond(State.collecting, rx.spinner(size="2"), rx.icon("refresh-cw", size=16)),
            rx.text("Обновить цены", display=rx.breakpoints(initial="none", sm="inline")),
            on_click=State.collect,
            disabled=State.collecting,
            variant="soft",
        ),
        add_product_dialog(),
        rx.color_mode.button(variant="ghost"),
        width="100%",
        align="center",
        padding=rx.breakpoints(initial="0.75em 1em", md="0.9em 1.5em"),
        border_bottom=f"1px solid {rx.color('gray', 4)}",
        background=rx.color("gray", 1),
        position="sticky",
        top="0",
        z_index="10",
    )


def add_product_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.trigger(
            rx.button(
                rx.icon("plus", size=16),
                rx.text("Добавить товар", display=rx.breakpoints(initial="none", sm="inline")),
            )
        ),
        rx.dialog.content(
            rx.dialog.title("Новый товар"),
            rx.dialog.description(
                "Ссылка на страницу товара (для сайтов с профилем скрапера) или id из демо-каталога.",
                size="2",
                margin_bottom="1em",
            ),
            rx.form(
                rx.vstack(
                    rx.select(["html", "demo"], name="source", default_value="html", width="100%"),
                    rx.input(
                        name="external_id", placeholder="https://… или demo-ssd", required=True, width="100%"
                    ),
                    rx.input(
                        name="target", placeholder="Целевая цена (необязательно)", type="number", width="100%"
                    ),
                    rx.hstack(
                        rx.dialog.close(
                            rx.button("Отмена", variant="soft", color_scheme="gray", type="button")
                        ),
                        rx.button("Добавить", type="submit"),
                        justify="end",
                        width="100%",
                    ),
                    spacing="3",
                ),
                on_submit=State.add_product,
                reset_on_submit=True,
            ),
            max_width="460px",
        ),
        open=State.add_open,
        on_open_change=State.set_add_open,
    )


# ---------------------------------------------------------------- product list
def verdict_badge(label, color, size="1") -> rx.Component:
    return rx.badge(label, color_scheme=color, variant="soft", radius="full", size=size)


def product_row(p: ProductCard) -> rx.Component:
    active = State.selected_id == p.id
    return rx.box(
        rx.vstack(
            rx.hstack(
                rx.text(p.title, size="2", weight="medium", trim="both", flex="1", min_width="0"),
                verdict_badge(p.verdict_label, p.verdict_color),
                width="100%",
                align="start",
            ),
            rx.hstack(
                rx.text(p.price, size="3", weight="bold"),
                rx.text(p.change, size="1", color_scheme=p.change_color, weight="medium"),
                rx.spacer(),
                rx.text(p.category, size="1", color_scheme="gray"),
                width="100%",
                align="baseline",
            ),
            spacing="1",
        ),
        on_click=State.select(p.id),
        cursor="pointer",
        padding="0.75em 0.9em",
        border_radius="var(--radius-3)",
        border=rx.cond(active, f"1px solid {rx.color('accent', 8)}", "1px solid transparent"),
        background=rx.cond(active, rx.color("accent", 3), "transparent"),
        _hover={"background": rx.cond(active, rx.color("accent", 3), rx.color("gray", 3))},
        width="100%",
    )


def sidebar() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.text("Отслеживаю", size="2", weight="bold"),
            rx.badge(State.products.length(), variant="surface", radius="full"),
            rx.spacer(),
            rx.cond(State.loading, rx.spinner(size="1")),
            width="100%",
            align="center",
            padding_x="0.4em",
        ),
        rx.foreach(State.products, product_row),
        width=rx.breakpoints(initial="100%", md="340px"),
        min_width=rx.breakpoints(initial="0", md="340px"),
        spacing="1",
        padding="1.25em 1em",
        border_right=rx.breakpoints(initial="none", md=f"1px solid {rx.color('gray', 4)}"),
    )


# ---------------------------------------------------------------- main panel
def stat(label: str, value, hint="", hint_color="gray") -> rx.Component:
    return rx.vstack(
        rx.text(label, size="1", color_scheme="gray", weight="medium"),
        rx.text(value, size="5", weight="bold"),
        rx.text(hint, size="1", color_scheme=hint_color, min_height="1.2em"),
        spacing="1",
        style=CARD,
        flex="1",
        min_width=rx.breakpoints(initial="100%", sm="170px"),
    )


def verdict_panel() -> rx.Component:
    return rx.hstack(
        rx.center(
            rx.icon(State.verdict_icon, size=26),
            width="52px",
            height="52px",
            border_radius="var(--radius-4)",
            background=rx.color(State.verdict_color, 4),
            color=rx.color(State.verdict_color, 11),
            flex_shrink="0",
        ),
        rx.vstack(
            rx.hstack(
                rx.text("Совет:", size="2", color_scheme="gray"),
                verdict_badge(State.verdict_label, State.verdict_color, size="2"),
                align="center",
            ),
            rx.text(State.reason, size="3"),
            spacing="1",
        ),
        align="center",
        spacing="4",
        style=CARD,
        background=rx.color(State.verdict_color, 2),
        border=f"1px solid {rx.color(State.verdict_color, 6)}",
        width="100%",
    )


def price_chart() -> rx.Component:
    return rx.vstack(
        rx.flex(
            rx.vstack(
                rx.text("История и прогноз на 14 дней", size="3", weight="bold"),
                rx.text(
                    rx.cond(State.model_name != "", State.model_name + " · " + State.model_quality, ""),
                    size="1",
                    color_scheme="gray",
                ),
                spacing="0",
            ),
            rx.spacer(),
            rx.segmented_control.root(
                rx.segmented_control.item("30 дн", value="30"),
                rx.segmented_control.item("90 дн", value="90"),
                rx.segmented_control.item("180 дн", value="180"),
                value=State.history_days,
                on_change=State.set_history_days,
                size="1",
                flex_shrink="0",
            ),
            # On phones the title and the period switch go on separate lines.
            direction=rx.breakpoints(initial="column", sm="row"),
            align=rx.breakpoints(initial="start", sm="center"),
            gap="2",
            width="100%",
        ),
        rx.recharts.composed_chart(
            rx.recharts.cartesian_grid(stroke_dasharray="3 3", stroke=rx.color("gray", 5), vertical=False),
            rx.recharts.area(
                data_key="band",
                stroke="none",
                fill=rx.color("amber", 8),
                fill_opacity=0.16,
                name="Интервал 80%",
                is_animation_active=False,
            ),
            rx.recharts.line(
                data_key="price",
                stroke=rx.color("accent", 9),
                stroke_width=2.2,
                dot=False,
                name="Цена",
                is_animation_active=False,
            ),
            rx.recharts.line(
                data_key="forecast",
                stroke=rx.color("amber", 10),
                stroke_width=2.2,
                stroke_dasharray="6 4",
                dot=False,
                name="Прогноз",
                is_animation_active=False,
            ),
            rx.recharts.x_axis(data_key="day", tick_line=False, min_tick_gap=24, font_size=12),
            rx.recharts.y_axis(
                domain=["auto", "auto"], tick_line=False, axis_line=False, width=64, font_size=12
            ),
            rx.recharts.graphing_tooltip(),
            rx.recharts.legend(
                vertical_align="top", height=30, icon_size=10, wrapper_style={"fontSize": "13px"}
            ),
            data=State.chart,
            width="100%",
            height=340,
        ),
        style=CARD,
        width="100%",
        spacing="3",
    )


def rule_row(r: Rule) -> rx.Component:
    return rx.hstack(
        rx.icon("bell", size=16, color=rx.color("accent", 10)),
        rx.text(r.label, size="2", weight="medium"),
        rx.text(r.threshold, size="2"),
        rx.spacer(),
        rx.text(r.fired, size="1", color_scheme="gray"),
        rx.icon_button(
            rx.icon("trash-2", size=14),
            variant="ghost",
            color_scheme="red",
            size="1",
            on_click=State.delete_rule(r.id),
        ),
        width="100%",
        align="center",
        padding_y="0.35em",
    )


def alerts_panel() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.text("Алерты в Telegram", size="3", weight="bold"),
            rx.spacer(),
            rx.icon("send", size=16, color=rx.color("gray", 9)),
            width="100%",
        ),
        rx.cond(
            State.rules.length() > 0,
            rx.vstack(rx.foreach(State.rules, rule_row), width="100%", spacing="0"),
            rx.text("Для этого товара алертов пока нет.", size="2", color_scheme="gray"),
        ),
        rx.form(
            rx.hstack(
                rx.select.root(
                    rx.select.trigger(width="210px"),
                    rx.select.content(*[rx.select.item(v, value=k) for k, v in RULE_KINDS.items()]),
                    value=State.new_rule_kind,
                    on_change=State.set_new_rule_kind,
                ),
                rx.input(name="threshold", placeholder="Порог", width="120px"),
                rx.button(rx.icon("plus", size=14), "Добавить", type="submit", variant="soft"),
                wrap="wrap",
                spacing="2",
            ),
            on_submit=State.add_rule,
            reset_on_submit=True,
            width="100%",
        ),
        style=CARD,
        width="100%",
        spacing="3",
    )


def product_panel() -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.vstack(
                rx.text(State.category, size="1", color_scheme="gray", weight="medium"),
                rx.heading(State.title, size=rx.breakpoints(initial="5", sm="7")),
                spacing="1",
            ),
            rx.spacer(),
            rx.cond(
                State.url != "",
                rx.link(
                    rx.button(rx.icon("external-link", size=14), "Открыть", variant="ghost"),
                    href=State.url,
                    is_external=True,
                ),
            ),
            rx.tooltip(
                rx.icon_button(
                    rx.icon("trash-2", size=16),
                    variant="ghost",
                    color_scheme="red",
                    on_click=State.delete_product,
                ),
                content="Перестать отслеживать",
            ),
            width="100%",
            align="end",
        ),
        verdict_panel(),
        rx.flex(
            stat("Текущая цена", State.current_price, State.change_7d, State.change_7d_color),
            stat("Диапазон за 90 дней", State.range_90d),
            stat("Ожидаемый минимум", State.expected_min, State.expected_min_hint),
            wrap="wrap",
            gap="3",
            width="100%",
        ),
        price_chart(),
        alerts_panel(),
        id="product-panel",
        scroll_margin_top="80px",  # leave room for the sticky header
        spacing="4",
        width="100%",
        max_width="1100px",
    )


def empty_state() -> rx.Component:
    return rx.vstack(
        rx.icon("radar", size=44, color=rx.color("accent", 9)),
        rx.heading("Пока ничего не отслеживается", size="6"),
        rx.text(
            "Добавьте товар или загрузите демо-данные: ", rx.code("priceradar demo"), color_scheme="gray"
        ),
        align="center",
        spacing="3",
        padding="4em",
    )


def main_area() -> rx.Component:
    return rx.box(
        rx.cond(
            ~State.api_ok,
            rx.callout(
                "Не могу подключиться к API. Запустите: priceradar serve",
                icon="plug-zap",
                color_scheme="red",
                margin_bottom="1em",
            ),
        ),
        rx.cond(
            State.products.length() > 0,
            product_panel(),
            rx.cond(State.loading, rx.center(rx.spinner(size="3"), padding="6em"), empty_state()),
        ),
        flex="1",
        padding=rx.breakpoints(initial="1em", md="1.75em 2em"),
        min_width="0",
    )


def index() -> rx.Component:
    return rx.vstack(
        header(),
        rx.flex(
            sidebar(),
            main_area(),
            direction=rx.breakpoints(initial="column", md="row"),
            width="100%",
            align="start",
        ),
        spacing="0",
        min_height="100vh",
        background=rx.color("gray", 2),
    )


app = rx.App(
    stylesheets=["https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap"],
    style={"font_family": "Inter, system-ui, sans-serif"},
)
app.add_page(index, title="PriceRadar · радар цен", on_load=State.load)
