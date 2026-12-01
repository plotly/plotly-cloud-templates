/*
 * When the map view jumps (a new uirevision: a region was picked or the view was
 * reset), Plotly sets the center before the zoom. At a low zoom MapLibre clamps the
 * latitude, so a jump from the world view to a city lands far south of it. Jumping
 * to both at once after the figure is updated avoids it.
 */
window.dash_clientside = Object.assign({}, window.dash_clientside, {
  cellTowers: {
    syncMap: function (figure) {
      const noUpdate = window.dash_clientside.no_update;
      const gd = document.querySelector("#map-graph .js-plotly-plot");
      if (!figure || !gd) {
        return noUpdate;
      }
      const layout = figure.layout || {};
      const mapLayout = layout.map || {};

      // Wait for Plotly to apply the new figure
      setTimeout(function () {
        const subplot = gd._fullLayout && gd._fullLayout.map && gd._fullLayout.map._subplot;
        if (!subplot || !subplot.map) {
          return;
        }
        const map = subplot.map;

        if (gd._towersRevision !== layout.uirevision && mapLayout.center) {
          gd._towersRevision = layout.uirevision;
          map.jumpTo({
            center: [mapLayout.center.lon, mapLayout.center.lat],
            zoom: mapLayout.zoom,
          });
          // After jumping to a region, report the exact area in view so that the
          // counts match what is on screen
          if ((layout.meta || {}).reportView) {
            const b = map.getBounds();
            const c = map.getCenter();
            window.dash_clientside.set_props("map-graph", {
              relayoutData: {
                "map.center": { lon: c.lng, lat: c.lat },
                "map.zoom": map.getZoom(),
                "map._derived": {
                  coordinates: [
                    [b.getWest(), b.getNorth()],
                    [b.getEast(), b.getNorth()],
                    [b.getEast(), b.getSouth()],
                    [b.getWest(), b.getSouth()],
                  ],
                },
              },
            });
          }
        }

      }, 50);
      return noUpdate;
    },
  },
});
