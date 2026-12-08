var dagfuncs = (window.dashAgGridFunctions = window.dashAgGridFunctions || {});

// In-cell horizontal bar: background gradient sized to the value (0-100 scale, or value/max).
dagfuncs.pctBar = function (params, color, max) {
  var v = params.value;
  if (v === null || v === undefined || isNaN(v)) { return {}; }
  var p = Math.max(0, Math.min(100, (v / (max || 100)) * 100));
  return {
    background: 'linear-gradient(90deg, ' + color + ' ' + p + '%, transparent ' + p + '%)',
    backgroundSize: '100% 62%', backgroundRepeat: 'no-repeat', backgroundPosition: 'center',
  };
};
