import sys
import io
import csv
import math
import datetime
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout,
    QVBoxLayout, QFrame, QSplitter, QLabel, QPushButton, 
    QSlider, QListWidget, QListWidgetItem, QProgressBar, QMessageBox
)
from PyQt6.QtCore import Qt, QTimer, QSize
from PyQt6.QtGui import QFont, QColor, QPalette, QPixmap, QPainter

# --- MOCK DATA MODEL ---
# Initial source of truth for all link data
MOCK_DATA = {
    'GPS_NMS_LINK': {'Bus': 'ARINC 429', 'Baud': 100, 'Voltage': 12.0, 'Shielded': True, 'BER': 0.001, 'Status': 'NOMINAL', 'Color': '#10B981', 'Jitter': 20},
    'NMS_FCC_LINK': {'Bus': 'ARINC 664', 'Baud': 1000, 'Voltage': 5.0, 'Shielded': True, 'BER': 0.005, 'Status': 'WARNING', 'Color': '#F59E0B', 'Jitter': 45},
    'FCC_SERVO_LINK': {'Bus': 'MIL-STD-1553', 'Baud': 50, 'Voltage': 28.0, 'Shielded': False, 'BER': 0.080, 'Status': 'CRITICAL', 'Color': '#EF4444', 'Jitter': 80},
}

class AeroLinkIntegrityMonitor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AeroLink Integrity Monitor (AIM)")
        self.setMinimumSize(QSize(1200, 700))
        self.selected_link_id = 'GPS_NMS_LINK'
        
        # Deep copy the mock data to manage dynamic state/simulation
        self.avionics_data_model = {k: v.copy() for k, v in MOCK_DATA.items()}
        # add simple time-series history for BER and jitter for each link
        for k, v in self.avionics_data_model.items():
            v.setdefault('history', {'time': [], 'ber': [], 'jitter': []})
        
        self._setup_dark_theme()
        self._setup_ui()
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_center_pane_visuals)
        self.timer.start(100) # Update visuals every 100ms
        
        # Initial call to populate the right pane
        self.update_right_pane_config(self.selected_link_id)
        # (Help/legend is provided in the left pane footer)

    def _setup_dark_theme(self):
        """Applies a dark, high-contrast theme using QPalette and QSS."""
        app = QApplication.instance()
        palette = QPalette()
        
        # Define the dark color scheme
        palette.setColor(QPalette.ColorRole.Window, QColor('#0F172A')) 
        palette.setColor(QPalette.ColorRole.WindowText, QColor('white'))
        palette.setColor(QPalette.ColorRole.Base, QColor('#1E293B')) 
        palette.setColor(QPalette.ColorRole.Text, QColor('white'))
        palette.setColor(QPalette.ColorRole.Button, QColor('#334155'))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor('white'))
        palette.setColor(QPalette.ColorRole.Highlight, QColor('#3B82F6')) 
        palette.setColor(QPalette.ColorRole.HighlightedText, QColor('white'))
        app.setPalette(palette)
        
        self.setStyleSheet("""
            QMainWindow, QSplitter { background-color: #071021; }
            QWidget { font-family: 'Segoe UI', 'Inter', Arial, sans-serif; color: #DFF8FF; }
            QFrame {
                background-color: #071826;
                border: 1px solid #122033;
                border-radius: 10px;
                padding: 12px;
            }
            /* Headers */
            QLabel.header { font-size: 16px; font-weight: 800; color: #A7F3FF; }
            QLabel.subheader { font-size: 12px; color: #9AD6FF; }

            /* Navigator */
            QListWidget { background-color: transparent; border: none; }
            QListWidget::item { padding: 10px; margin-bottom: 6px; border-radius: 6px; }
            QListWidget::item:selected { background-color: rgba(59,130,246,0.14); color: #E6F7FF; }

            /* Buttons */
            QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #081221, stop:1 #0f2a3a); color: #E6F7FF; border-radius: 8px; padding: 8px 12px; border: 1px solid rgba(255,255,255,0.03); }
            QPushButton.primary { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #0f62fe, stop:1 #7f5af0); color: white; }
            QPushButton.danger { background: #EF4444; color: white; }

            /* Controls */
            QSlider::groove:horizontal { height: 8px; background: #0f2430; border-radius: 4px; }
            QSlider::handle:horizontal { background: #3B82F6; width: 14px; border-radius: 7px; }

            /* Report area */
            QLabel.report { background-color: #071828; border: 1px dashed #122233; padding: 12px; border-radius: 8px; }
            QProgressBar { border: 1px solid #122033; border-radius: 6px; background: #071021; color: #E6F7FF; }
        """)

    def _setup_ui(self):
        """Sets up the main three-column layout."""
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.setCentralWidget(main_splitter)

        # 1. Left Pane: Subsystem Navigator
        main_splitter.addWidget(self.create_left_pane())

        # 2. Center Pane: DFD Visualization (Status Monitor)
        main_splitter.addWidget(self.create_center_pane())

        # 3. Right Pane: Configuration & Control
        main_splitter.addWidget(self.create_right_pane())

        # Set initial sizes: Left(1.5) : Center(4) : Right(2.5)
        main_splitter.setSizes([200, 700, 300])

    # --- Pane Creation Methods ---

    def create_left_pane(self):
        """Generates the Subsystem Navigator with a clickable list."""
        container = QFrame()
        layout = QVBoxLayout(container)
        
        # Header with small icon
        header_icon = QLabel()
        header_icon.setPixmap(self._create_icon_pixmap('#10B981', 14))
        header_icon.setToolTip('Subsystem navigator')

        header = QLabel("Subsystem Navigator")
        header.setProperty('class', 'header')
        header.setStyleSheet("color: #10B981; font-weight:800; font-size:15px;")
        header_layout = QHBoxLayout()
        header_layout.addWidget(header_icon)
        header_layout.addWidget(header)
        header_layout.addStretch()
        layout.addLayout(header_layout)
        
        
        self.link_list = QListWidget()
        for link_id in self.avionics_data_model.keys():
            QListWidgetItem(link_id, self.link_list)

        self.link_list.setCurrentRow(0)
        self.link_list.currentRowChanged.connect(
            lambda index: self.update_right_pane_config(self.link_list.item(index).text())
        )
        layout.addWidget(self.link_list)

        # System Compatibility Check Feature
        integration_label = QLabel("✅  New Module Integration")
        integration_label.setStyleSheet("color: #3B82F6; font-weight:700;")
        layout.addWidget(integration_label)

        btn_run_check = QPushButton("Run Compatibility Check")
        btn_run_check.setProperty('class', 'primary')
        btn_run_check.setToolTip("Run an automated compatibility check for the selected module and link")
        btn_run_check.clicked.connect(self.run_compatibility_check)
        layout.addWidget(btn_run_check)
        
        # Link Reset Button
        btn_reset = QPushButton("Reset All Links")
        btn_reset.setToolTip("Restore baseline values for all simulated links")
        btn_reset.clicked.connect(self.reset_all_links)
        layout.addWidget(btn_reset)
        
        # Legend / quick help button at bottom
        legend = QLabel()
        legend.setText("<b>Legend:</b> <span style='color:#10B981;'>● NOMINAL</span>  <span style='color:#F59E0B;'>● WARNING</span>  <span style='color:#EF4444;'>● CRITICAL</span>")
        legend.setStyleSheet("margin-top:8px; font-size:11px;")
        layout.addWidget(legend)

        help_btn = QPushButton("Help")
        help_btn.setToolTip("Open help: BER, jitter and status thresholds explained")
        help_btn.clicked.connect(self._show_help_dialog)
        layout.addWidget(help_btn)

        layout.addStretch()
        return container

    def create_center_pane(self):
        """Generates the primary DFD Status and BER/Jitter Monitor area."""
        container = QFrame()
        layout = QVBoxLayout(container)
        
        # Enhanced header with icon and better spacing
        header_layout = QHBoxLayout()
        header_icon = QLabel()
        header_icon.setPixmap(self._create_icon_pixmap('#F59E0B', 16))
        header = QLabel("Real-time Link Status Monitor")
        header.setFont(QFont("Inter", 13, QFont.Weight.Bold))
        header.setStyleSheet("""
            color: #F59E0B;
            margin-bottom: 12px;
            padding: 8px;
            border-bottom: 2px solid #334155;
        """)
        header_layout.addWidget(header_icon)
        header_layout.addWidget(header)
        header_layout.addStretch()
        layout.addLayout(header_layout)
        
        # DFD Status Display with improved styling
        self.dfd_display = QLabel()
        self.dfd_display.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dfd_display.setFont(QFont("Inter", 16, QFont.Weight.Bold))
        self.dfd_display.setText("Select a link to view status.")
        self.dfd_display.setStyleSheet("""
            background-color: #334155;
            color: white;
            min-height: 120px;
            border-radius: 10px;
            margin: 10px 0;
            padding: 15px;
            border: 1px solid rgba(255, 255, 255, 0.1);
        """)
        layout.addWidget(self.dfd_display)

        # Matplotlib canvas for live BER and jitter plots with improved styling
        self.figure = plt.Figure(figsize=(8, 3), dpi=100, facecolor='#071826')
        self.canvas = FigureCanvas(self.figure)
        self.ax_ber = self.figure.add_subplot(121)
        self.ax_jitter = self.figure.add_subplot(122)
        
        # Configure style for both plots
        for ax in [self.ax_ber, self.ax_jitter]:
            ax.set_facecolor('#0F172A')
            ax.grid(True, linestyle='--', alpha=0.3, color='#4B5563')
            ax.tick_params(colors='#94A3B8', direction='out')
            for spine in ax.spines.values():
                spine.set_color('#334155')
        
        self.figure.tight_layout(pad=2.0)
        layout.addWidget(self.canvas, 1)

        # Enhanced Report/Jitter Monitor with better styling
        report_container = QFrame()
        report_container.setStyleSheet("""
            QFrame {
                background-color: #0F172A;
                border: 1px solid #334155;
                border-radius: 8px;
                margin-top: 12px;
            }
        """)
        report_layout = QVBoxLayout(report_container)
        
        report_header = QLabel("System Status Report")
        report_header.setFont(QFont("Inter", 11, QFont.Weight.Bold))
        report_header.setStyleSheet("color: #3B82F6; margin-bottom: 8px;")
        
        self.report_area = QLabel("System Report / Jitter Monitor")
        self.report_area.setFont(QFont("Inter", 10))
        self.report_area.setWordWrap(True)
        self.report_area.setObjectName('reportArea')
        self.report_area.setStyleSheet("""
            color: #DFF8FF;
            padding: 12px;
            background-color: rgba(15, 23, 42, 0.6);
            border-radius: 6px;
        """)
        
        report_layout.addWidget(report_header)
        report_layout.addWidget(self.report_area)
        layout.addWidget(report_container, 1) # Stretch factor 1
        
        return container
    
    def create_right_pane(self):
        """Generates the Configuration & Control area (context-sensitive)."""
        container = QFrame()
        self.config_layout = QVBoxLayout(container)
        
        header = QLabel("Interface Configuration")
        header.setFont(QFont("Inter", 12, QFont.Weight.Bold))
        header.setStyleSheet("color: #EF4444; margin-bottom: 10px;")
        self.config_layout.addWidget(header)
        
        # Placeholder for dynamic content
        self.config_dynamic_area = QWidget()
        self.config_dynamic_layout = QVBoxLayout(self.config_dynamic_area)
        self.config_layout.addWidget(self.config_dynamic_area)
        # Export buttons (CSV / PDF) for current selection
        export_row = QHBoxLayout()
        btn_export_csv = QPushButton("Export CSV")
        btn_export_csv.setToolTip("Export current link history and config to CSV")
        btn_export_csv.clicked.connect(self.export_csv_current)
        btn_export_pdf = QPushButton("Export PDF")
        btn_export_pdf.setToolTip("Export a printable PDF report for the current link")
        btn_export_pdf.clicked.connect(self.export_pdf_current)
        export_row.addWidget(btn_export_csv)
        export_row.addWidget(btn_export_pdf)
        self.config_layout.addLayout(export_row)
        
        self.config_layout.addStretch()
        return container

    # --- Helper UI & export methods ---
    def _create_icon_pixmap(self, color_hex, size=16):
        """Create a small circular pixmap used as a polished icon."""
        pix = QPixmap(size, size)
        pix.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(color_hex))
        painter.setPen(QColor(color_hex))
        painter.drawEllipse(0, 0, size-1, size-1)
        painter.end()
        return pix

    def _show_help_dialog(self):
        msg = QMessageBox(self)
        msg.setWindowTitle("AIM — Quick Help")
        help_text = (
            "<h3>Understanding the Dashboard</h3>"
            "<ul>"
            "<li><b>BER</b> — Bit Error Rate: fraction of bits incorrectly received. Lower is better.</li>"
            "<li><b>Jitter</b> — Timing variation (μs). Lower is better for deterministic links.</li>"
            "<li><b>Status</b> — NOMINAL (green), WARNING (orange), CRITICAL (red).</li>"
            "</ul>"
            "<p>Use the baud slider to simulate throughput changes; use "
            "<i>Simulate EMI Spike</i> to trigger a transient error state and Toggle Shielding to mitigate it.</p>"
        )
        msg.setText(help_text)
        msg.setStyleSheet("QMessageBox { background-color: #0F172A; color: #DFF8FF; }")
        msg.exec()

    def export_csv_current(self):
        link_id = self.selected_link_id
        data = self.avionics_data_model.get(link_id)
        if not data:
            return
        hist = data.get('history', {})
        now = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{link_id}_report_{now}.csv"
        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['timestamp', 'ber', 'jitter'])
            for t, b, j in zip(hist.get('time', []), hist.get('ber', []), hist.get('jitter', [])):
                writer.writerow([t.isoformat(), f"{b:.6f}", j])
        QMessageBox.information(self, 'Export CSV', f'Exported CSV to {filename}')

    def export_pdf_current(self):
        link_id = self.selected_link_id
        data = self.avionics_data_model.get(link_id)
        if not data:
            return
        hist = data.get('history', {})
        now = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{link_id}_report_{now}.pdf"
        # Create a simple report figure
        fig = plt.figure(figsize=(6, 8))
        fig.clf()
        ax_text = fig.add_subplot(211)
        ax_plot = fig.add_subplot(212)
        ax_text.axis('off')
        report_lines = [f"Report — {link_id}", f"Status: {data['Status']}", f"BER: {data['BER']:.6f}", f"Jitter: {data['Jitter']} μs", f"Bus: {data['Bus']}", f"Shielded: {data['Shielded']}"]
        ax_text.text(0, 1, '\n'.join(report_lines), fontsize=12, va='top')
        # plot last N points
        times = hist.get('time', [])
        bers = hist.get('ber', [])
        ax_plot.plot(bers, label='BER', color='#2aa3f2')
        ax_plot.set_title('BER history (most recent to latest)')
        ax_plot.set_xlabel('Samples')
        ax_plot.set_ylabel('BER')
        ax_plot.legend()
        fig.tight_layout()
        fig.savefig(filename)
        plt.close(fig)
        QMessageBox.information(self, 'Export PDF', f'Exported PDF to {filename}')

    # --- Core Logic Methods ---

    def update_center_pane_visuals(self):
        """
        Updates the center pane status box dynamically based on the selected link's BER.
        This runs repeatedly via QTimer.
        """
        data = self.avionics_data_model.get(self.selected_link_id, {})
        if not data: return
        
        color = data['Color']
        status = data['Status']
        ber = data['BER']
        jitter = data['Jitter']

        # Update DFD Status Box
        dfd_html = f"""
        <div style="padding: 15px; border-radius: 12px; background-color: {color}; color: #0F172A; margin: 10px;">
            <p style="font-size: 24px;">{status}</p>
            <p style="font-size: 14px;">Bit Error Rate: {ber:.4f}</p>
        </div>
        """
        self.dfd_display.setText(dfd_html)

        # append to history (timestamped)
        hist = data.setdefault('history', {'time': [], 'ber': [], 'jitter': []})
        hist['time'].append(datetime.datetime.now())
        hist['ber'].append(ber)
        hist['jitter'].append(jitter)
        # keep a limited history
        max_pts = 200
        if len(hist['time']) > max_pts:
            hist['time'] = hist['time'][-max_pts:]
            hist['ber'] = hist['ber'][-max_pts:]
            hist['jitter'] = hist['jitter'][-max_pts:]

            # Update plots (BER and jitter) with enhanced styling
            try:
                self.ax_ber.clear()
                self.ax_jitter.clear()
                
                # Restore style settings after clear
                for ax in [self.ax_ber, self.ax_jitter]:
                    ax.set_facecolor('#0F172A')
                    ax.grid(True, linestyle='--', alpha=0.3, color='#4B5563')
                    ax.tick_params(colors='#94A3B8', direction='out')
                    for spine in ax.spines.values():
                        spine.set_color('#334155')
                
                if hist['ber']:
                    xs = list(range(-len(hist['ber'])+1, 1))
                    self.ax_ber.plot(xs, hist['ber'], color='#10B981', linewidth=2)
                    self.ax_ber.set_title('BER', color='#E2E8F0', pad=10)
                    self.ax_ber.set_ylim(0, max(max(hist['ber']) * 1.2, 0.001))
                    self.ax_ber.fill_between(xs, hist['ber'], color='#10B981', alpha=0.1)
                else:
                    self.ax_ber.text(0.5, 0.5, 'No data', ha='center', color='#94A3B8')
                
                if hist['jitter']:
                    xs = list(range(-len(hist['jitter'])+1, 1))
                    self.ax_jitter.plot(xs, hist['jitter'], color='#F59E0B', linewidth=2)
                    self.ax_jitter.set_title('Jitter (μs)', color='#E2E8F0', pad=10)
                    self.ax_jitter.fill_between(xs, hist['jitter'], color='#F59E0B', alpha=0.1)
                else:
                    self.ax_jitter.text(0.5, 0.5, 'No data', ha='center', color='#94A3B8')
                
                self.figure.tight_layout(pad=2.0)
                self.canvas.draw_idle()
            except Exception:
                pass        # Enhanced report area with better formatted HTML and styling
        report_html = f"""
            <div style='background-color: rgba(15, 23, 42, 0.4); padding: 12px; border-radius: 6px;'>
                <h4 style='margin:0 0 10px 0; color: #60A5FA; font-size: 14px; border-bottom: 1px solid #334155; padding-bottom: 6px;'>
                    System Link Report — {self.selected_link_id}
                </h4>
                <div style='display: grid; grid-template-columns: auto 1fr; gap: 8px; margin-top: 8px;'>
                    <div style='color: #94A3B8;'><b>Current Jitter:</b></div>
                    <div style='color: #F59E0B;'>{jitter} μs</div>
                    
                    <div style='color: #94A3B8;'><b>Bus Type:</b></div>
                    <div style='color: #DFF8FF;'>{data['Bus']}</div>
                    
                    <div style='color: #94A3B8;'><b>Shielding:</b></div>
                    <div style='color: {"#10B981" if data["Shielded"] else "#EF4444"};'>
                        {'Active' if data['Shielded'] else 'Disabled'}
                    </div>
                    
                    <div style='color: #94A3B8;'><b>Simulated Noise:</b></div>
                    <div style='color: {"#EF4444" if data["BER"] > 0.05 else "#10B981"};'>
                        {'High' if data['BER'] > 0.05 else 'None'}
                    </div>
                </div>
            </div>
        """
        self.report_area.setText(report_html)


    def update_right_pane_config(self, link_id):
        """Updates the Right Pane based on the selected link ID from the DFD/Navigator."""
        self.selected_link_id = link_id
        data = self.avionics_data_model.get(link_id, {})
        
        # Clear existing widgets in the dynamic area
        while self.config_dynamic_layout.count():
            child = self.config_dynamic_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not data:
            self.config_dynamic_layout.addWidget(QLabel(f"No configuration data for {link_id}."))
            self.update_center_pane_visuals() # Update center pane to reflect new selection
            return

        # --- Link Title ---
        title = QLabel(f"Selected Link: <font color='{data['Color']}'>{link_id}</font>")
        title.setFont(QFont("Inter", 14, QFont.Weight.Bold))
        self.config_dynamic_layout.addWidget(title)
        
        # --- Protocol Configuration ---
        bus_label = QLabel(f"Bus Standard: {data.get('Bus', 'N/A')}")
        bus_label.setStyleSheet("margin-top: 10px;")
        self.config_dynamic_layout.addWidget(bus_label)
        
        # --- Baud Rate Slider ---
        self.config_dynamic_layout.addWidget(QLabel("\nBaud Rate (Mbps):"))
        self.baud_label = QLabel(f"{data.get('Baud', 0)} Mbps")
        self.config_dynamic_layout.addWidget(self.baud_label)
        
        self.baud_slider = QSlider(Qt.Orientation.Horizontal)
        self.baud_slider.setRange(10, 1000) 
        self.baud_slider.setValue(data.get('Baud', 10))
        self.baud_slider.setSingleStep(10)
        
        self.baud_slider.valueChanged.connect(self.update_baud_rate)
        self.config_dynamic_layout.addWidget(self.baud_slider)
        
        # --- EMI/EMC Controls ---
        emi_label = QLabel("\nEMI/EMC Simulation")
        emi_label.setStyleSheet("margin-top: 10px;")
        self.config_dynamic_layout.addWidget(emi_label)
        
        btn_emi = QPushButton("Simulate EMI Spike")
        btn_emi.clicked.connect(self.simulate_emi)
        btn_emi.setStyleSheet("background-color: #EF4444; color: white; border-radius: 4px; padding: 8px;")
        self.config_dynamic_layout.addWidget(btn_emi)
        
        btn_shielding = QPushButton(f"Toggle Shielding ({'ON' if data['Shielded'] else 'OFF'})")
        btn_shielding.clicked.connect(self.toggle_shielding)
        self.config_dynamic_layout.addWidget(btn_shielding)
        
        self.config_dynamic_layout.addStretch()
        self.update_center_pane_visuals() # Update center pane to reflect new selection

    # --- Interaction Handlers ---

    def run_compatibility_check(self):
        """Simulates the System Compatibility Check and updates the report area."""
        report = (
            "Compatibility Check Results (AI Monitor)\n\n"
            "Protocol: FAIL - Requires ARINC 664 Bridge.\n"
            "Latency: WARNING - +12 μs added.\n"
            "Power Budget: PASS - 27W margin.\n"
        )
        # Use QMessageBox instead of report_area for the check result for immediate visibility
        msg = QMessageBox()
        msg.setWindowTitle("Compatibility Check Results")
        msg.setText(report)
        msg.setStyleSheet("""
            QMessageBox {
                background-color: #1E293B;
                color: white;
                border: 2px solid #3B82F6;
                border-radius: 8px;
                padding: 10px;
            }
            QMessageBox QLabel {
                color: #E2E8F0;
                font-size: 12px;
                font-family: 'Segoe UI', sans-serif;
            }
            QMessageBox QPushButton {
                background-color: #3B82F6;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 12px;
                min-width: 80px;
            }
            QMessageBox QPushButton:hover {
                background-color: #2563EB;
            }
        """)
        msg.exec()
        
    def update_baud_rate(self, value):
        """Handles baud rate slider change and updates data/UI."""
        link = self.avionics_data_model[self.selected_link_id]
        link['Baud'] = value
        self.baud_label.setText(f"{value} Mbps")
        
        # Simulate BER impact based on baud rate
        if value > 800:
             link['BER'] = 0.009
             link['Status'] = 'WARNING'
             link['Color'] = '#F59E0B'
        elif link['BER'] > 0.07:
             # If a spike is active, keep it active unless reset
             pass 
        else:
             link['BER'] = MOCK_DATA[self.selected_link_id]['BER'] * (100 / value)
             link['Status'] = 'NOMINAL' if link['BER'] < 0.005 else 'WARNING'
             link['Color'] = '#10B981' if link['BER'] < 0.005 else '#F59E0B'

    def simulate_emi(self):
        """Forces the current link into a CRITICAL state with high BER and Jitter."""
        link = self.avionics_data_model[self.selected_link_id]
        
        link['Status'] = 'CRITICAL'
        link['Color'] = '#EF4444'
        link['BER'] = 0.15  # Simulated high error rate
        link['Jitter'] = 95 # Simulated high jitter

        self.update_right_pane_config(self.selected_link_id)
        
    def toggle_shielding(self):
        """Toggles the link's simulated shielding status."""
        link = self.avionics_data_model[self.selected_link_id]
        link['Shielded'] = not link['Shielded']
        
        if link['Shielded'] and link['Status'] == 'CRITICAL' and link['BER'] == 0.15:
            # If shielding is activated during an EMI spike, mitigate it
            link['BER'] = 0.010
            link['Jitter'] = 30
            link['Status'] = 'WARNING'
            link['Color'] = '#F59E0B'

        self.update_right_pane_config(self.selected_link_id)
        
    def reset_all_links(self):
        """Resets all links to their original mock data state."""
        reply = QMessageBox.question(self, 'Confirm Reset', 'Reset all links to baseline values?', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            self.avionics_data_model = {k: v.copy() for k, v in MOCK_DATA.items()}
            # re-init histories
            for k, v in self.avionics_data_model.items():
                v.setdefault('history', {'time': [], 'ber': [], 'jitter': []})
            self.update_right_pane_config(self.selected_link_id)

if __name__ == '__main__':
    # Initialize QApplication and run the monitor
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    
    window = AeroLinkIntegrityMonitor()
    window.show()
    sys.exit(app.exec())
