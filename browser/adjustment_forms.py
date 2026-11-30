from html import escape
from urllib.parse import quote

from browser.wall_view import board_axis_directions


def proof_url(key):
    return '/proofs/' + quote(key, safe='')


def render_turn_form(proof):
    action = proof_url(proof.key) + '/turn'
    return (f'<form method="post" action="{action}"><label>逆时针转向 '
            '<select name="quarters"><option value="1">90°</option>'
            '<option value="2">180°</option><option value="3">270°</option></select></label>'
            '<button>转向</button></form>')


def render_nudge_forms(proof):
    position = proof.require_position()
    action = proof_url(proof.key) + '/nudge'
    board_x, board_y = board_axis_directions(position.frame)
    options = (('board', '板', board_x, board_y), ('wall', '墙', '右', '上'))
    groups = []
    for code in position.points:
        marker = escape(code)
        forms = []
        for reference, label, x_direction, y_direction in options:
            forms.append(
                f'<form method="post" action="{action}">'
                f'<input type="hidden" name="marker" value="{marker}">'
                f'<input type="hidden" name="reference" value="{reference}">'
                f'<label>{label}轴 <select name="axis">'
                f'<option value="x">{label}横轴（正向在墙上向{x_direction}）</option>'
                f'<option value="y">{label}纵轴（正向在墙上向{y_direction}）</option>'
                '</select></label><label>位移（mm） '
                '<input name="millimetres" type="number" step="1" required></label>'
                f'<button>沿{label}轴微调</button></form>'
            )
        groups.append(f'<fieldset><legend>定位标 {marker}</legend>{"".join(forms)}</fieldset>')
    return ''.join(groups)


def render_undo_form(proof, turn_number):
    action = proof_url(proof.key) + '/undo'
    return (f'<form method="post" action="{action}">'
            f'<input type="hidden" name="turn" value="{turn_number}">'
            f'<button>撤销转向 {turn_number}</button></form>')
