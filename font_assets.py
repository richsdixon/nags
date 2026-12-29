"""Self-contained Figtree typography shared by every generated HTML page."""
import base64
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def embedded_figtree_css():
    fonts = Path(__file__).with_name('fonts')
    license_text = '\n'.join(line.rstrip() for line in (fonts/'OFL.txt').read_text().splitlines()).replace('*/', '* /')
    rules = ['/* Embedded Figtree font software.\n'+license_text+'\n*/']
    for filename, style in [('Figtree-Variable.ttf','normal'), ('Figtree-VariableItalic.ttf','italic')]:
        data = base64.b64encode((fonts/filename).read_bytes()).decode('ascii')
        rules.append('@font-face{font-family:"Figtree";src:url("data:font/ttf;base64,'+data+
            '") format("truetype");font-style:'+style+';font-weight:300 900;font-display:block}')
    rules.append('html,body,body *,body *::before,body *::after{font-family:"Figtree"!important}'
        'html{font-synthesis:none}')
    return '\n'.join(rules)
