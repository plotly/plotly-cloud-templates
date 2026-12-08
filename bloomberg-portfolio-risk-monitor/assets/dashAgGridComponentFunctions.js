var dagcomponentfuncs = (window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {});

// Diverging in-cell bar for active weight (portfolio minus benchmark, pts).
dagcomponentfuncs.ActiveBar = function (props) {
    var v = props.value;
    if (v === null || v === undefined || isNaN(v)) return React.createElement('span', null, '—');
    var max = 6;  // pts that fill half the cell
    var w = Math.min(Math.abs(v) / max, 1) * 50;
    var pos = v >= 0;
    var bar = React.createElement('div', {style: {
        position: 'absolute', top: 4, bottom: 4, height: 'auto',
        left: pos ? '50%' : (50 - w) + '%', width: w + '%',
        background: pos ? 'rgba(251,139,30,0.75)' : 'rgba(77,155,255,0.75)'}});
    var mid = React.createElement('div', {style: {
        position: 'absolute', top: 0, bottom: 0, left: '50%', width: 1, background: '#3A3A3A'}});
    var label = React.createElement('span', {style: {
        position: 'relative', zIndex: 1, color: '#E6E6E6', fontWeight: 600, fontSize: 11, lineHeight: '16px',
        float: pos ? 'right' : 'left', padding: '0 4px'}}, (pos ? '+' : '') + v.toFixed(2));
    return React.createElement('div', {style: {position: 'relative', width: '100%', height: '100%'}},
        mid, bar, label);
};

// Terminal action: copies "<security> DES <GO>"; equities also get a link to the public quote page.
dagcomponentfuncs.TerminalCell = function (props) {
    var d = props.data || {};
    var cmd = (d.security || '') + ' DES <GO>';
    var btn = React.createElement('button', {
        title: 'Copy Terminal command: ' + cmd,
        style: {background: 'transparent', border: '1px solid #FB8B1E', color: '#FB8B1E', cursor: 'pointer',
                fontFamily: 'inherit', fontSize: 10, padding: '1px 6px', marginRight: 6},
        onClick: function (e) {
            e.stopPropagation();
            var b = e.currentTarget;
            if (navigator.clipboard) { navigator.clipboard.writeText(cmd); }
            b.textContent = 'COPIED';
            setTimeout(function () { b.textContent = 'DES <GO>'; }, 1200);
        }}, 'DES <GO>');
    var link = d.bbg_url ? React.createElement('a', {
        href: d.bbg_url, target: '_blank', rel: 'noopener noreferrer', title: 'Open public Bloomberg quote page',
        style: {color: '#4D9BFF', textDecoration: 'none'},
        onClick: function (e) { e.stopPropagation(); }}, 'Quote ↗') : null;
    return React.createElement('div', {style: {display: 'flex', alignItems: 'center', height: '100%'}}, btn, link);
};
