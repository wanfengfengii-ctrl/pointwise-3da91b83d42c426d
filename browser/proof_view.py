from dataclasses import dataclass
from html import escape

from browser.adjustment_forms import proof_url, render_nudge_forms, render_turn_form, render_undo_form
from browser.push_view import push_form
from browser.wall_view import render_board_axes, render_wall_axes, render_wall_points
from mount.action_log import count_actions, current_actions
from mount.workbench import ProofState, load_proof
from obstacles.wall import WallLayout, list_walls, load_wall
from patterns.revisions import list_revisions


@dataclass(frozen=True)
class ProofView:
    proof: ProofState
    wall: WallLayout | None
    revisions: tuple[tuple[int, str], ...]
    walls: tuple[tuple[str, str], ...]
    turns: tuple[int, ...]
    action_count: int


def get_proof_view(db, key):
    proof = load_proof(db, key)
    position = proof.position
    wall = load_wall(db, position.wall) if position is not None else None
    turns = tuple(action.number for action in current_actions(db, key)
                  if action.kind == 'turn' and not action.voided)
    return ProofView(proof, wall, list_revisions(db), list_walls(db), turns,
                     count_actions(db, key))


def _choices(choices, selected):
    options = []
    for value, label in choices:
        selection = ' selected' if value == selected else ''
        options.append(f'<option value="{escape(str(value))}"{selection}>{escape(label)}</option>')
    return ''.join(options)


def _placement_form(view):
    position = view.proof.position
    revision = position.revision if position else None
    wall = position.wall if position else None
    x = position.frame.x if position else 0
    y = position.frame.y if position else 0
    quarters = position.frame.quarters if position else 0
    revisions = _choices(((number, f'{name} · 版 {number}') for number, name in view.revisions), revision)
    walls = _choices(view.walls, wall)
    directions = _choices(((value, f'{value * 90}°') for value in range(4)), quarters)
    return (f'<form method="post" action="{proof_url(view.proof.key)}/place">'
            f'<label>板样版 <select name="revision" required>{revisions}</select></label>'
            f'<label>墙面 <select name="wall" required>{walls}</select></label>'
            f'<label>原点横坐标 <input name="x" type="number" value="{x}" required></label>'
            f'<label>原点纵坐标 <input name="y" type="number" value="{y}" required></label>'
            f'<label>逆时针方向 <select name="quarters">{directions}</select></label>'
            '<button>试装</button></form>')


def _freeze_form(proof):
    return (f'<form method="post" action="{proof_url(proof.key)}/freeze">'
            '<label>挂装图名称 <input name="name" required></label><button>冻结挂装图</button></form>')


def render_proof(view, *, error=None):
    proof = view.proof
    position = proof.position
    attrs = f'data-proof="{escape(proof.key)}" data-actions="{view.action_count}"'
    contents = [f'<h1>{escape(proof.title)}</h1>']
    if error is not None:
        contents.append(f'<p role="alert">{escape(str(error))}</p>')
    if position is None:
        contents.append('<p>校样尚未试装。</p>')
    else:
        frame = position.frame
        rect = position.footprint
        attrs += (f' data-revision="{position.revision}" data-wall="{escape(position.wall)}"'
                  f' data-head="{proof.action_id}" data-quarters="{frame.quarters}"'
                  f' data-origin="{frame.x},{frame.y}" data-outline="{rect.left},{rect.bottom},{rect.right},{rect.top}"')
        contents.extend((render_wall_axes(view.wall), render_board_axes(frame),
                         f'<p>板样版 {position.revision}　原点 ({frame.x},{frame.y})　轮廓 {rect}</p>',
                         render_wall_points(position.points)))
    contents.append(_placement_form(view))
    if position is not None:
        contents.append(render_turn_form(proof))
        contents.extend(render_undo_form(proof, turn) for turn in view.turns)
        contents.append(render_nudge_forms(proof))
        contents.append(push_form(proof.key, proof.action_id))
    contents.append(_freeze_form(proof))
    return f'<article id="proof" {attrs}>{"".join(contents)}</article>'
