// Draws every chart on the page.
// The server puts the charts in CHARTS as { id: plotlyFigure }, and the page
// has a matching <div id="chart-ID"> for each one.

const darkMode = window.matchMedia("(prefers-color-scheme: dark)").matches;

for (const [id, figure] of Object.entries(CHARTS)) {
  const element = document.getElementById("chart-" + id);
  if (!element) continue;

  const hasData = figure.data.some(trace => (trace.x || trace.z || []).length > 0);
  if (!hasData) {
    element.innerHTML = '<p class="empty">Nothing to show for the current filters.</p>';
    continue;
  }

  // In dark mode, switch text and grid lines to colours that read on a dark background.
  if (darkMode) {
    figure.layout.font.color = "#c3c2b7";
    figure.layout.xaxis.gridcolor = figure.layout.yaxis.gridcolor = "#2c2c2a";
    figure.layout.xaxis.linecolor = figure.layout.yaxis.linecolor = "#383835";
  }

  Plotly.newPlot(element, figure.data, figure.layout, {
    responsive: true,
    displaylogo: false,
    modeBarButtonsToRemove: ["lasso2d", "select2d"],
  });
}
