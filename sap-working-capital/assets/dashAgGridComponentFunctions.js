var dagcomponentfuncs = (window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {});

// Aging-bucket pill (matches BUCKET_COLORS in app.py)
var BUCKET_PILL = {
  "Not yet due": ["#D9F1FF", "#00557F"],
  "1–30 days": ["#FFF0C2", "#7A5200"],
  "31–60 days": ["#FFDDB3", "#8A4400"],
  "61–90 days": ["#FFCDB8", "#8A2A00"],
  "> 90 days": ["#AA0808", "#FFFFFF"],
};

dagcomponentfuncs.BucketPill = function (props) {
  var v = props.value;
  if (!v) return null;
  var c = BUCKET_PILL[v] || ["#EEEEEE", "#333333"];
  return React.createElement("span", {
    style: {background: c[0], color: c[1], borderRadius: "999px", padding: "2px 10px",
            fontSize: "12px", fontWeight: 600, whiteSpace: "nowrap"},
  }, v);
};

// "Open in SAP Fiori" icon link (value = full launchpad URL)
dagcomponentfuncs.SapLink = function (props) {
  if (!props.value) return null;
  var p = function (d) { return React.createElement("path", {d: d}); };
  return React.createElement("a", {
    href: props.value, target: "_blank", rel: "noopener noreferrer", title: "Open in SAP Fiori",
    style: {display: "inline-flex", alignItems: "center", color: "#0070F2"},
  }, React.createElement("svg", {
    width: 16, height: 16, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor",
    strokeWidth: 2, strokeLinecap: "round", strokeLinejoin: "round",
  }, p("M12 6H6a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6"), p("M11 13l9-9"), p("M15 4h5v5")));
};
