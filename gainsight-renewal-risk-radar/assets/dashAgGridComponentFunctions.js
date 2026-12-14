var dagcomponentfuncs = (window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {});
var dagfuncs = (window.dashAgGridFunctions = window.dashAgGridFunctions || {});

// Deep link to the Gainsight C360 page (value = full URL built in app.py)
dagcomponentfuncs.GsLink = function (props) {
  if (!props.value) { return null; }
  return React.createElement('a', {
    href: props.value, target: '_blank', rel: 'noopener noreferrer', className: 'gs-link',
    title: 'Open in Gainsight C360', onClick: function (e) { e.stopPropagation(); }
  }, '↗');
};

// Health score pill: red < 50, amber 50-69, green 70+
dagcomponentfuncs.ScorePill = function (props) {
  var v = props.value;
  if (v === null || v === undefined || isNaN(v)) { return '—'; }
  var c = v < 50 ? ['#FDECEC', '#C2272D'] : v < 70 ? ['#FFF4D6', '#8A6500'] : ['#E3F5EC', '#1F7A55'];
  return React.createElement('span', { className: 'gs-pill', style: { background: c[0], color: c[1] } }, Math.round(v));
};

// CTA priority pill
dagcomponentfuncs.PriorityPill = function (props) {
  var v = props.value;
  if (!v || v === '—') { return '—'; }
  var m = { High: ['#FDECEC', '#C2272D'], Medium: ['#FFF4D6', '#8A6500'], Low: ['#EEF1F5', '#5B6D86'] };
  var c = m[v] || m.Low;
  return React.createElement('span', { className: 'gs-pill', style: { background: c[0], color: c[1], fontSize: '11px' } }, v);
};

// In-cell ARR bar (log-scaled percent precomputed in app.py as ArrPct)
dagfuncs.arrBar = function (params) {
  var p = (params.data && params.data.ArrPct) || 0;
  return { background: 'linear-gradient(90deg, rgba(36,104,237,0.22) ' + p + '%, transparent ' + p + '%)',
           fontVariantNumeric: 'tabular-nums' };
};
