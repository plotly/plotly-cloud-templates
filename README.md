# Plotly Cloud Templates

A collection of ready-to-publish Dash application templates built with 100% open-source software and optimized for [Plotly Cloud](https://cloud.plotly.com).

## 🚀 Available Templates

This repository contains a diverse collection of Dash applications that showcase different use cases and functionalities:

### 🎮 Games & Interactive Apps
- **[Werdle](./werdle/)** - A Wordle-inspired word guessing game
- **[Sudoku](./sudoku/)** - Interactive Sudoku puzzle game with multiple difficulty levels
- **[Guess the Flag](./guess-the-flag/)** - Educational flag identification game
- **[Tamadashi](./tamadashi/)** - Interactive dashboard application

### 📊 Data Visualization & Analytics
- **[Movie Genre Trends](./movie-genre-trends/)** - Analyze and visualize movie genre popularity over time
- **[Montreal Metro Incidents](./montreal-metro-incidents/)** - Transit incident data analysis and visualization
- **[Montreal Events](./montreal-events/)** - Event tracking and analytics dashboard
- **[Coffee Flavours](./coffee-flavours/)** - Coffee data visualization and analysis
- **[Wind Energy Demo](./wind-energy-demo/)** - Power flows between U.S. grid operators and hub-height wind during winter storms Uri and Elliott, on real EIA-930 and ERA5 data
- **[US Vessel Traffic](./us-vessel-traffic/)** - Ten million AIS ship position reports from one day in US waters, rendered with Datashader, with a speed chart kept fast by plotly-resampler
- **[Bridge Structural Health Monitoring](./bridge-sensor-explorer/)** - 31.2 million samples from a day of structural health monitoring on a cable-stayed bridge, explored in one zoomable chart with plotly-resampler

### ✍️ Database Write-back
- **[Downtime Reason Coding](./downtime-reason-coding/)** - Code why a bottling line stopped and save it to a SQLite database on a Plotly Cloud persistent filesystem; the report reads every visitor's saves back, and the demo data resets every hour

### 📰 Content & News
- **[Dash News](./dash-news/)** - Modern, responsive news dashboard template

### 🏢 Enterprise System Demos
Each one is built on synthetic data that uses the source system's real API field names. Every grid row opens a record detail view and links back to the record in the source system. A "Connect to …" drawer shows how to wire up the live data.
- **[Salesforce Pipeline Analytics](./salesforce-pipeline-analytics/)** - Pipeline health and bookings vs quota, styled like Salesforce Lightning
- **[Gainsight Renewal Risk Radar](./gainsight-renewal-risk-radar/)** - Which renewals are at risk in the next two quarters, and why
- **[SAP Working Capital](./sap-working-capital/)** - Where working capital is tied up across receivables and inventory, styled like an SAP Fiori object page
- **[Bloomberg Portfolio Risk Monitor](./bloomberg-portfolio-risk-monitor/)** - Portfolio vs benchmark performance and risk concentration, styled like the Bloomberg Terminal
- **[Zendesk SLA & Backlog Monitor](./zendesk-sla-backlog-monitor/)** - Are we keeping our SLAs, and where the backlog comes from, laid out as a weekly report
- **[HubSpot Marketing ROI](./hubspot-marketing-roi/)** - Which campaigns pay off, and the health of the email program

## 🛠️ Technology Stack

All templates are built using 100% open-source technologies:

- **[Dash](https://dash.plotly.com/)** - Web framework for building analytical web applications
- **[Plotly](https://plotly.com/python/)** - Interactive plotting and visualization library
- **[Pandas](https://pandas.pydata.org/)** - Data manipulation and analysis
- **[Gunicorn](https://gunicorn.org/)** - Python WSGI HTTP Server for publishing
- **Additional libraries** as needed per template (see individual `requirements.txt` files)

## ⚡ Quick Start

### Publish to Plotly Cloud (Recommended)

1. Visit [cloud.plotly.com](https://cloud.plotly.com)
2. Create a new app and drag and drop all the files for a given template
3. Plotly Cloud will automatically detect the `requirements.txt` and publish your app!

### Run Locally

1. **Clone the repository**:
   ```bash
   git clone https://github.com/your-username/plotly-cloud-templates.git
   cd plotly-cloud-templates
   ```

2. **Navigate to your chosen template**:
   ```bash
   cd <template-name>  # e.g., cd werdle
   ```

3. **Create a virtual environment** (recommended):
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

4. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

5. **Run the application**:
   ```bash
   python app.py
   ```

6. **Open your browser** and navigate to `http://127.0.0.1:8050`

## 📁 Template Structure

Each template follows a consistent structure:

```
template-name/
├── app.py              # Main Dash application
├── requirements.txt    # Python dependencies
├── assets/            # CSS, images, and other static files
├── data/              # Data files (if applicable)
└── README.md          # Template-specific documentation
```

## 🚀 Publish to Plotly Cloud

[Plotly Cloud](https://cloud.plotly.com) makes it incredibly easy to publish these templates:

1. **No server management** - Focus on your app, not infrastructure
2. **Automatic scaling** - Handle traffic spikes seamlessly
3. **Built-in authentication** - Secure your apps with ease
4. **Custom domains** - Use your own domain name
5. **Collaboration tools** - Share and collaborate on apps
6. **Enterprise features** - Advanced security and compliance options

## 💡 "Why Plotly" drawer and source link

Every app shows a **View source** button, linking to the app's folder in this repo, and a **Why Plotly** button that opens a Dash Enterprise pitch drawer. Each app has its own copy of `why_plotly.py` so it deploys on its own. The source lives in [`shared_components/why_plotly.py`](./shared_components/why_plotly.py): edit it there, then run `python shared_components/sync.py` to update every app. See [`shared_components/README.md`](./shared_components/README.md).

## 🤝 Contributing

We welcome contributions! Feel free to:

- Add new templates
- Improve existing templates  
- Fix bugs or enhance documentation
- Share your deployed apps

## 🔗 Links

- [Plotly Cloud](https://cloud.plotly.com) - Publish your Dash apps
- [Dash Documentation](https://dash.plotly.com/) - Learn more about Dash
- [Plotly](https://plotly.com/) - Plotly graphing library docs
- [Dash Community Forum](https://community.plotly.com/) - Get help and share ideas

---
