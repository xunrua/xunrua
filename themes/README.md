# Theme Management

This repository maintains multiple themed versions of the GitHub profile README.

## Themes

### v1.0 · Mochi Garden (Active)

- **Version**: `v1.0`
- **Idea**: One card. Intro with a mochi mascot perched on the name (blinks, says "biu~"), a 30-day commit line chart that draws itself in with a mochi riding on today's point, and a toolbox of stack chips plus a language bar (languages weighted per repo).
- **Palette**: Sakura pinks (`#FFF0E4` → `#FFA6C4`) on soft pastel (`#FFF8FB` / `#F4F6FF`), night version on `#17162B`
- **Animation**: Pure CSS inside the SVGs (GitHub keeps it), no JS
- **Location**: Root `README.md` + `assets/v1/` + `scripts/generate_profile.py`
- **Superseded drafts**: "Code Weather Station" (commit `d29c42d`) only lives in git history.

### Genshin Impact - Raiden Shogun

- **Tag**: `theme/genshin-raiden`
- **Primary**: Purple (#9b6dff)
- **Character**: Raiden Shogun (雷电将军)
- **Location**: `themes/genshin/`
- **Backup commit**: The original theme is tagged via git.

### Manchester City FC

- **Tag**: `archive/mancity` (initial tag: `theme/mancity`)
- **Primary**: Sky Blue (#6CABDD)
- **Secondary**: Navy (#1C2C5B)
- **Accent**: Gold (#FFCE00)
- **Club**: Manchester City FC
- **Location**: `themes/mancity/`
- **Status**: Archived (final 4-3-3 formation + SVG divider edition)

## Switching Themes

To switch between themes:

```bash
# Restore Genshin theme from tag
git checkout theme/genshin-raiden -- .
git add -A
git commit -m "chore: switch to genshin theme"

# Restore Manchester City theme from archived tag
git checkout archive/mancity -- .
git add -A
git commit -m "chore: switch to mancity theme"
```

## Directory Structure

```
themes/
  genshin/
    README.md          # Original Genshin README
    assets/            # Element icons, Raiden portrait
  mancity/
    README.md          # Final Manchester City README (4-3-3 layout)
    assets/            # Typing SVG + mancity/{crest.svg, divider.svg}
```

The root `README.md` and `assets/` directory always reflect the currently active theme.
