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
        color = theme.gold if self.selected else theme.panel_alt
        if not self.enabled:
            color = theme.disabled
        elif hovered:
            color = theme.blue
        pygame_module.draw.rect(surface, color, self.rect, border_radius=theme.radius)
        pygame_module.draw.rect(surface, theme.border, self.rect, width=1, border_radius=theme.radius)
        text = font.render(self.label, True, theme.black if self.selected else theme.white)
        surface.blit(text, text.get_rect(center=self.rect.center))

