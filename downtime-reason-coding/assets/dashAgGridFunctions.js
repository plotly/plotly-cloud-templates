// Helpers for the AG Grids. The reason list lives in Python (plant.py) and reaches
// the grid through dashGridOptions.context, so it is defined in one place only.
var dagfuncs = (window.dashAgGridFunctions = window.dashAgGridFunctions || {});

// Changing the category clears a reason that no longer fits
dagfuncs.setCategory = function (params) {
    if (params.newValue === params.oldValue) return false;
    params.data.category = params.newValue;
    var reasons = (params.context && params.context.reasons) || {};
    if ((reasons[params.newValue] || []).indexOf(params.data.reason) < 0) {
        params.data.reason = null;
    }
    setTimeout(function () {
        params.api.refreshCells({ rowNodes: [params.node], force: true });
    }, 0);
    return true;
};

dagfuncs.rowStatus = function (params) {
    var d = params.data;
    if (d.saved) return "Saved";
    if (d.category && d.reason && d.action) return "Ready to save";
    return "To classify";
};
