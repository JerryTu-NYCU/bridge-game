from dataclasses import dataclass


@dataclass
class Button:
    rect: object
    label: str
    enabled: bool = True
    selected: bool = False

    def contains(self, point):
        return self.rect.collidepoint(point)

    def draw(self, surface, pygame_module, font, theme, hovered=False):
        shadow_rect = self.rect.move(0, 3)
        pygame_module.draw.rect(surface, theme.shadow, shadow_rect, border_radius=theme.radius)
        color = theme.gold if self.selected else theme.panel_alt
        if not self.enabled:
            color = theme.disabled
        elif hovered:
            color = theme.blue
        elif self.selected:
            color = theme.gold
        pygame_module.draw.rect(surface, color, self.rect, border_radius=theme.radius)
        border = theme.cream if hovered and self.enabled else theme.border
        pygame_module.draw.rect(surface, border, self.rect, width=2 if hovered else 1, border_radius=theme.radius)
        text_color = theme.black if self.selected else theme.white
        if not self.enabled:
            text_color = theme.muted
        text = font.render(self.label, True, text_color)
        surface.blit(text, text.get_rect(center=self.rect.center))
