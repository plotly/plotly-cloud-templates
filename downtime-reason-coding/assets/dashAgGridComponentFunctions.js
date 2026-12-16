// Cell renderers for the AG Grids
var dagcomponentfuncs = (window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {});

// Category colours, kept in sync with CAT_COLORS in app.py
var CAT_COLORS = {
    Mechanical: "#257de0",
    Electrical: "#f47230",
    Material: "#00b894",
    Changeover: "#f2a600",
    Quality: "#ee7fac",
    People: "#008a17",
};

var STATUS = {
    "Saved": { cls: "pill pill-saved", icon: "✓ " },
    "Ready to save": { cls: "pill pill-ready", icon: "● " },
    "To classify": { cls: "pill pill-todo", icon: "○ " },
};

dagcomponentfuncs.StatusPill = function (props) {
    var s = STATUS[props.value] || STATUS["To classify"];
    return React.createElement("span", { className: s.cls }, s.icon + props.value);
};

dagcomponentfuncs.SourcePill = function (props) {
    var cls = props.value === "You" ? "pill pill-you" : "pill pill-other";
    return React.createElement("span", { className: cls }, props.value);
};

dagcomponentfuncs.CategoryDot = function (props) {
    return React.createElement("span", { className: "cat-dot" }, [
        React.createElement("span", { key: "s", className: "swatch", style: { background: CAT_COLORS[props.value] } }),
        props.value,
    ]);
};

// A native dropdown inside the cell: always visible, opens on one click, and starts
// on "Choose…" so nothing is picked by accident. Options come from
// cellRendererParams.values, or for the reason column from the row's category
// (dependsOn) using the reason lists passed in dashGridOptions.context.
dagcomponentfuncs.SelectCell = function (props) {
    if (props.data.saved) {
        return React.createElement("span", { className: "locked-value" }, props.value || "");
    }
    var values = props.values;
    if (props.dependsOn) {
        var parent = props.data[props.dependsOn];
        values = parent ? (props.context.reasons[parent] || []) : [];
    }
    var placeholder = props.dependsOn && !props.data[props.dependsOn] ? "Category first" : "Choose…";
    var options = [React.createElement("option", { key: "", value: "", disabled: true }, placeholder)].concat(
        values.map(function (v) { return React.createElement("option", { key: v, value: v }, v); })
    );
    return React.createElement("select", {
        className: "cell-select" + (props.value ? "" : " is-empty"),
        value: props.value || "",
        disabled: values.length === 0,
        "aria-label": props.colDef.headerName,
        onChange: function (e) { props.setValue(e.target.value); },
    }, options);
};
