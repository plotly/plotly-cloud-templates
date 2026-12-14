var dagcomponentfuncs = (window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {});
var dagfuncs = (window.dashAgGridFunctions = window.dashAgGridFunctions || {});

// Icon link that opens the record in Salesforce (value = URL).
dagcomponentfuncs.SfLink = function (props) {
  if (!props.value) return null;
  return React.createElement('a', {
    href: props.value, target: '_blank', rel: 'noopener noreferrer',
    title: 'Open in Salesforce', className: 'sf-open-link',
    onClick: function (e) { e.stopPropagation(); },
  }, React.createElement('svg', {width: 14, height: 14, viewBox: '0 0 24 24', fill: 'none',
    stroke: 'currentColor', strokeWidth: 2.2, strokeLinecap: 'round', strokeLinejoin: 'round'},
    React.createElement('path', {d: 'M14 4h6v6'}), React.createElement('path', {d: 'M20 4l-9 9'}),
    React.createElement('path', {d: 'M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5'})));
};

// Text that links to another Salesforce record; props.urlField names the data field holding the URL.
dagcomponentfuncs.UrlLink = function (props) {
  var url = props.data && props.data[props.urlField];
  if (!url) return props.value;
  return React.createElement('a', {
    href: url, target: '_blank', rel: 'noopener noreferrer', className: 'sf-text-link',
    onClick: function (e) { e.stopPropagation(); },
  }, props.value);
};

// Coloured pill; props.colors maps value -> [background, text colour].
dagcomponentfuncs.Pill = function (props) {
  var c = (props.colors && props.colors[props.value]) || ['#ECEBEA', '#444'];
  return React.createElement('span', {className: 'sf-pill', style: {background: c[0], color: c[1]}}, props.value);
};

// Slipped flag: days the close date has been pushed out.
dagcomponentfuncs.SlipPill = function (props) {
  var d = props.value || 0;
  if (d <= 0) return React.createElement('span', {style: {color: '#AAA'}}, '—');
  var n = props.data.PushCount || 1;
  var hot = d >= 45;
  return React.createElement('span', {
    className: 'sf-pill', title: 'Close date pushed ' + n + 'x',
    style: {background: hot ? '#FEDED8' : '#FFE9CC', color: hot ? '#8E030F' : '#8A4B00'},
  }, '+' + d + 'd · ' + n + 'x');
};

// In-cell bar: background gradient sized to value / max.
dagfuncs.cellBar = function (params, max, rgb) {
  if (params.value == null) return {};
  var p = Math.max(0, Math.min(100, (params.value / max) * 100));
  return {
    background: 'linear-gradient(90deg, rgba(' + rgb + ',0.22) ' + p + '%, transparent ' + p + '%)',
    fontWeight: 600,
  };
};
