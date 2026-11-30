"""运板单与封墙的网页渲染。"""
from html import escape
from urllib.parse import quote

from transport.orders import STATUS_LABELS


def push_form(proof_key, action_id):
    action = '/proofs/' + quote(proof_key, safe='') + '/push'
    return (
        f'<form method="post" action="{action}">'
        f'<input type="hidden" name="action" value="{action_id}">'
        '<fieldset><legend>签发直推运板单（按当前所见动作）</legend>'
        '<label>终点原点横坐标 <input name="end_x" type="number" step="1" required></label>'
        '<label>终点原点纵坐标 <input name="end_y" type="number" step="1" required></label>'
        '<button>签发运板单</button></fieldset></form>'
    )


def render_order(order):
    status = escape(STATUS_LABELS[order.status])
    stop_seal = '' if order.stop_seal is None else f' data-stop-seal="{order.stop_seal}"'
    return (
        f'<article id="order" data-order="{order.number}" data-wall="{escape(order.wall)}"'
        f' data-action="{order.action}" data-status="{escape(order.status)}"'
        f' data-start="{order.start_origin[0]},{order.start_origin[1]}"'
        f' data-end="{order.end_origin[0]},{order.end_origin[1]}"'
        f' data-sweep="{escape(",".join(str(v) for v in order.sweep.coordinates()))}"{stop_seal}>'
        f'<h1>运板单 {order.number}</h1>'
        f'<p>墙面 {escape(order.wall)}　状态 <strong>{status}</strong>　'
        f'来源校样 {escape(order.proof)}　所见动作 {order.action}　'
        f'板样版 {order.revision}　同向四分之一转 {order.quarters}</p>'
        '<table><caption>固定单号、两端与扫掠范围（mm）</caption><thead><tr>'
        '<th>起点原点</th><th>终点原点</th><th>起点轮廓</th><th>终点轮廓</th><th>整段扫掠</th>'
        '</tr></thead><tbody><tr>'
        f'<td>{order.start_origin[0]},{order.start_origin[1]}</td>'
        f'<td>{order.end_origin[0]},{order.end_origin[1]}</td>'
        f'<td>{escape(str(order.start_outline))}</td>'
        f'<td>{escape(str(order.end_outline))}</td>'
        f'<td>{escape(str(order.sweep))}</td>'
        '</tr></tbody></table>'
        f'<p><a href="/orders/{order.number}">按单号查回</a></p></article>'
    )


def render_order_row(order):
    return (
        f'<tr data-order="{order.number}" data-status="{escape(order.status)}">'
        f'<th scope="row"><a href="/orders/{order.number}">{order.number}</a></th>'
        f'<td>{escape(order.wall)}</td><td>{escape(STATUS_LABELS[order.status])}</td>'
        f'<td>{order.start_origin[0]},{order.start_origin[1]}</td>'
        f'<td>{order.end_origin[0]},{order.end_origin[1]}</td>'
        f'<td>{escape(str(order.sweep))}</td></tr>'
    )


def render_orders_table(orders, caption):
    rows = ''.join(render_order_row(order) for order in orders)
    return (
        '<table><caption>' + escape(caption) + '</caption><thead><tr>'
        '<th>单号</th><th>墙面</th><th>状态</th><th>起点</th><th>终点</th><th>扫掠</th>'
        f'</tr></thead><tbody>{rows}</tbody></table>'
    )


def render_basis(basis):
    lines = []
    for key, label in (
        ('anchor_order', '封墙前同墙最大单号'),
        ('affected_orders', '受影响旧单'),
        ('pushing_orders', '已首办待完工的旧单'),
        ('available_orders', '尚未首办、生效时停办的旧单'),
        ('unfinished_orders', '仍可首办或推运中的旧单'),
        ('completed_orders', '已完工旧单'),
        ('stopped_orders', '已停办旧单'),
        ('effected_orders', '生效时停办的旧单'),
    ):
        if key not in basis:
            continue
        value = basis[key]
        if isinstance(value, (list, tuple)):
            text = '、'.join(str(item) for item in value) or '无'
        else:
            text = str(value)
        lines.append(
            f'<tr data-basis="{escape(key)}"><th scope="row">{escape(label)}</th>'
            f'<td>{escape(text)}</td></tr>'
        )
    return ('<table><caption>核对依据</caption><tbody>' + ''.join(lines) + '</tbody></table>')


def render_seal(seal):
    from transport.sealing import SEAL_LABELS
    status = escape(SEAL_LABELS[seal.status])
    rect = ','.join(str(v) for v in seal.rect.coordinates())
    return (
        f'<article id="seal" data-seal="{seal.number}" data-wall="{escape(seal.wall)}"'
        f' data-status="{escape(seal.status)}" data-rect="{escape(rect)}"'
        f' data-anchor="{seal.anchor_order}">'
        f'<h1>封墙号 {seal.number}</h1>'
        f'<p>墙面 {escape(seal.wall)}　状态 <strong>{status}</strong>　'
        f'封区（左,下,右,上）{escape(rect)} mm</p>'
        f'{render_basis(seal.basis)}'
        '<form method="post" action="/wall/seals/check">'
        f'<input type="hidden" name="number" value="{seal.number}">'
        '<button>恢复联络后续核</button></form>'
        f'<p><a href="/wall/seals/{seal.number}">按封墙号查回</a></p></article>'
    )


def render_wall_seals(seals):
    if not seals:
        return '<p>本墙尚无封墙申请。</p>'
    rows = ''.join(
        f'<tr data-seal="{seal.number}" data-status="{escape(seal.status)}">'
        f'<th scope="row"><a href="/wall/seals/{seal.number}">{seal.number}</a></th>'
        f'<td>{escape(",".join(str(v) for v in seal.rect.coordinates()))}</td>'
        f'<td>{escape({"pending": "待核", "effective": "生效"}[seal.status])}</td></tr>'
        for seal in seals
    )
    return ('<table><caption>封墙记录</caption><thead><tr><th>封墙号</th><th>封区</th>'
            f'<th>状态</th></tr></thead><tbody>{rows}</tbody></table>')
