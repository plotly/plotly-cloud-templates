var dagcomponentfuncs = (window.dashAgGridComponentFunctions = window.dashAgGridComponentFunctions || {});

// Icon link that opens the record in HubSpot in a new tab (does not trigger the row click).
dagcomponentfuncs.OpenLink = function (props) {
  if (!props.value) { return null; }
  return React.createElement('a', {
    href: props.value, target: '_blank', rel: 'noopener noreferrer', title: 'Open in HubSpot',
    onClick: function (e) { e.stopPropagation(); },
    style: { color: '#FF5C35', fontWeight: 700, textDecoration: 'none', fontSize: '15px' },
  }, '↗');
};

// Campaign status pill.
dagcomponentfuncs.StatusPill = function (props) {
  var live = props.value === 'In progress';
  return React.createElement('span', {
    style: {
      display: 'inline-block', padding: '1px 10px', borderRadius: '10px', fontSize: '11px', fontWeight: 600,
      lineHeight: '18px', background: live ? '#D6F5F0' : '#EAF0F6', color: live ? '#00826F' : '#516F90',
    },
  }, props.value);
};

// Source dot + label (colour comes from the row's group_color).
dagcomponentfuncs.SourceDot = function (props) {
  return React.createElement('span', null,
    React.createElement('span', {
      style: { display: 'inline-block', width: 9, height: 9, borderRadius: '50%', marginRight: 6,
               background: props.data.group_color },
    }),
    props.value);
};
