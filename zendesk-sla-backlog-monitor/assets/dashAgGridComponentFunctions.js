var dagcomponentfuncs = (window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {});

// Icon link that opens the ticket in the Zendesk agent workspace (new tab).
dagcomponentfuncs.ZdLink = function (props) {
  if (!props.value) { return null; }
  return React.createElement("a", {
    href: props.value, target: "_blank", rel: "noopener noreferrer", title: "Open in Zendesk",
    className: "zd-link", onClick: function (e) { e.stopPropagation(); },
  }, "↗");
};

// Text that links to a related Zendesk record (href comes from another field of the row).
dagcomponentfuncs.ZdTextLink = function (props) {
  var href = props.data && props.hrefField ? props.data[props.hrefField] : null;
  if (!href || !props.value) { return props.value; }
  return React.createElement("a", {
    href: href, target: "_blank", rel: "noopener noreferrer", className: "zd-textlink",
    onClick: function (e) { e.stopPropagation(); },
  }, props.value);
};

// Coloured pill for status / priority values.
dagcomponentfuncs.ZdPill = function (props) {
  if (!props.value) { return null; }
  var kind = (props.kind || "status") + "-" + props.value;
  return React.createElement("span", { className: "zd-pill zd-pill-" + kind }, props.value);
};

// Background bar sized to the share of SLA target already consumed (red / amber / green).
var dagfuncs = (window.dashAgGridFunctions = window.dashAgGridFunctions || {});
dagfuncs.zdSlaBar = function (params) {
  var d = params.data;
  if (!d || d.used_pct == null) { return null; }
  var w = Math.max(0, Math.min(100, d.used_pct * 100));
  var col = d.sla_state === "Breached" ? "rgba(205,54,66,0.28)" :
            d.sla_state === "At risk" ? "rgba(214,115,5,0.28)" : "rgba(3,127,82,0.20)";
  return { background: "linear-gradient(90deg," + col + " " + w + "%, transparent " + w + "%)" };
};
