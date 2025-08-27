"""
SUMO Multi-Scenario Analysis Script
Automatically runs multiple SUMO scenarios, extracts metrics, and generates comparison plots.
"""

import os
import subprocess
import xml.etree.ElementTree as ET
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import logging
from typing import Dict
import numpy as np
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class SUMOScenarioAnalyzer:
    """
    A comprehensive class for running SUMO scenarios and analyzing results.
    """
    
    def __init__(self, sumo_binary: str = "sumo"):
        """
        Initialize the analyzer.
        
        Args:
            sumo_binary: SUMO executable name (use "sumo-gui" for GUI version)
        """
        self.sumo_binary = sumo_binary
        self.scenarios = ["baseline", "lane_block", "no_bus_stops", "no_rickshaw", "combined_improvement_NS_RR", "combined_improvement_ALL_RR"]
        self.results = {}
        
        # Create analysis_results folder if not exists
        os.makedirs("analysis_results", exist_ok=True)
        
        # Set up matplotlib style
        try:
            plt.style.use('seaborn-v0_8-whitegrid')
            sns.set_palette("husl")
        except:
            plt.style.use('default')
    
    def run_scenario(self, scenario_name: str) -> bool:
        """Run a single SUMO scenario."""
        config_file = f"{scenario_name}/{scenario_name}.sumocfg"
        
        if not os.path.exists(config_file):
            logger.error(f"Config file not found: {config_file}")
            return False
        
        logger.info(f"Running scenario: {scenario_name}")
        
        try:
            original_cwd = os.getcwd()
            os.chdir(scenario_name)
            
            result = subprocess.run([self.sumo_binary, "-c", f"{scenario_name}.sumocfg"], 
                                  capture_output=True, text=True, timeout=300)
            
            os.chdir(original_cwd)
            
            if result.returncode == 0:
                logger.info(f"Successfully completed scenario: {scenario_name}")
                return True
            else:
                logger.error(f"SUMO failed for {scenario_name}: {result.stderr}")
                return False
                
        except Exception as e:
            logger.error(f"Error running scenario {scenario_name}: {str(e)}")
            os.chdir(original_cwd)
            return False
    
    def extract_tripinfo_metrics(self, scenario_name: str) -> Dict:
        """Extract metrics from tripinfo.xml file."""
        tripinfo_file = f"{scenario_name}/tripinfo.xml"
        
        if not os.path.exists(tripinfo_file):
            logger.warning(f"tripinfo.xml not found for scenario {scenario_name}")
            return {}
        
        try:
            tree = ET.parse(tripinfo_file)
            root = tree.getroot()
            
            travel_times = []
            waiting_times = []
            route_lengths = []
            speeds = []
            
            for trip in root.findall('tripinfo'):
                duration = float(trip.get('duration', 0))
                waiting_time = float(trip.get('waitingTime', 0))
                route_length = float(trip.get('routeLength', 0))
                
                travel_times.append(duration)
                waiting_times.append(waiting_time)
                route_lengths.append(route_length)
                
                if duration > 0 and route_length > 0:
                    speeds.append(route_length / duration)
            
            metrics = {
                'scenario': scenario_name,
                'total_trips': len(travel_times),
                'avg_travel_time': np.mean(travel_times) if travel_times else 0,
                'std_travel_time': np.std(travel_times) if travel_times else 0,
                'min_travel_time': np.min(travel_times) if travel_times else 0,
                'max_travel_time': np.max(travel_times) if travel_times else 0,
                'avg_waiting_time': np.mean(waiting_times) if waiting_times else 0,
                'avg_route_length': np.mean(route_lengths) if route_lengths else 0,
                'avg_speed': np.mean(speeds) if speeds else 0,
                'travel_times_raw': travel_times
            }
            
            logger.info(f"Extracted metrics for {scenario_name}: {metrics['total_trips']} trips, "
                       f"avg travel time: {metrics['avg_travel_time']:.2f}s")
            
            return metrics
            
        except Exception as e:
            logger.error(f"Error parsing tripinfo.xml for {scenario_name}: {str(e)}")
            return {}
    
    def extract_summary_metrics(self, scenario_name: str) -> Dict:
        """Extract metrics from summary.xml file."""
        summary_file = f"{scenario_name}/summary.xml"
        
        if not os.path.exists(summary_file):
            logger.warning(f"summary.xml not found for scenario {scenario_name}")
            return {}
        
        try:
            tree = ET.parse(summary_file)
            root = tree.getroot()
            
            steps = root.findall('step')
            if not steps:
                return {}
            
            last_step = steps[-1]
            
            metrics = {
                'simulation_time': float(last_step.get('time', 0)),
                'vehicles_loaded': int(last_step.get('loaded', 0)),
                'vehicles_inserted': int(last_step.get('inserted', 0)),
                'vehicles_running': int(last_step.get('running', 0)),
                'vehicles_waiting': int(last_step.get('waiting', 0)),
                'mean_waiting_time': float(last_step.get('meanWaitingTime', 0)),
                'mean_travel_time': float(last_step.get('meanTravelTime', 0))
            }
            
            return metrics
            
        except Exception as e:
            logger.error(f"Error parsing summary.xml for {scenario_name}: {str(e)}")
            return {}
    
    def run_all_scenarios(self) -> None:
        """Run all scenarios and extract metrics."""
        logger.info("Starting analysis of all scenarios...")
        
        for scenario in self.scenarios:
            logger.info(f"Processing scenario: {scenario}")
            
            # Run the scenario
            if not self.run_scenario(scenario):
                logger.error(f"Failed to run scenario {scenario}, skipping...")
                continue
            
            # Extract metrics
            tripinfo_metrics = self.extract_tripinfo_metrics(scenario)
            summary_metrics = self.extract_summary_metrics(scenario)
            
            # Combine metrics
            combined_metrics = {**tripinfo_metrics, **summary_metrics}
            self.results[scenario] = combined_metrics
        
        logger.info(f"Completed analysis. Results collected for {len(self.results)} scenarios.")
    
    def create_comparison_dataframe(self) -> pd.DataFrame:
        """
        Create a pandas DataFrame for easy comparison and analysis.
        
        Returns:
            pd.DataFrame: DataFrame with scenario comparison metrics
        """
        comparison_data = []
        
        for scenario, metrics in self.results.items():
            if metrics:  # Only include scenarios with valid metrics
                comparison_data.append({
                    'Scenario': scenario.replace('_', ' ').title(),
                    'Average Travel Time (s)': metrics.get('avg_travel_time', 0),
                    'Std Travel Time (s)': metrics.get('std_travel_time', 0),
                    'Average Waiting Time (s)': metrics.get('avg_waiting_time', 0),
                    'Total Trips': metrics.get('total_trips', 0),
                    'Average Speed (m/s)': metrics.get('avg_speed', 0),
                    'Average Route Length (m)': metrics.get('avg_route_length', 0)
                })
        
        return pd.DataFrame(comparison_data)
    
    def plot_travel_time_comparison(self) -> None:
        """Create bar chart comparing average travel times across scenarios."""
        df = self.create_comparison_dataframe()
        
        if df.empty:
            logger.warning("No data available for plotting")
            return
        
        # Create figure with subplots
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
        
        # Bar chart
        bars = ax1.bar(df['Scenario'], df['Average Travel Time (s)'], 
                      color=['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd'])
        ax1.set_title('Average Travel Time Comparison', fontsize=14, fontweight='bold')
        ax1.set_xlabel('Scenarios', fontsize=12)
        ax1.set_ylabel('Average Travel Time (seconds)', fontsize=12)
        ax1.tick_params(axis='x', rotation=45)
        
        # Add value labels on bars
        for bar, value in zip(bars, df['Average Travel Time (s)']):
            ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 5,
                    f'{value:.1f}s', ha='center', va='bottom', fontweight='bold')
        
        # Line plot for trend visualization
        ax2.plot(df['Scenario'], df['Average Travel Time (s)'], 
                marker='o', linewidth=2, markersize=8, color='#ff6b6b')
        ax2.set_title('Travel Time Trend Across Scenarios', fontsize=14, fontweight='bold')
        ax2.set_xlabel('Scenarios', fontsize=12)
        ax2.set_ylabel('Average Travel Time (seconds)', fontsize=12)
        ax2.tick_params(axis='x', rotation=45)
        ax2.grid(True, alpha=0.3)
        
        # Add value labels on points
        for i, (scenario, time) in enumerate(zip(df['Scenario'], df['Average Travel Time (s)'])):
            ax2.annotate(f'{time:.1f}s', (i, time), textcoords="offset points", 
                        xytext=(0,10), ha='center', fontweight='bold')
        
        plt.tight_layout()
        plt.savefig('analysis_results/travel_time_comparison.png', dpi=300, bbox_inches='tight')
        plt.show()
    
    def plot_comprehensive_comparison(self) -> None:
        """Create comprehensive comparison plots."""
        df = self.create_comparison_dataframe()
        
        if df.empty:
            logger.warning("No data available for plotting")
            return
        
        # Create a 2x2 subplot
        fig, axes = plt.subplots(2, 2, figsize=(16, 12))
        fig.suptitle('Comprehensive Scenario Comparison', fontsize=16, fontweight='bold')
        
        # Plot 1: Travel Time vs Waiting Time
        scatter = axes[0,0].scatter(df['Average Travel Time (s)'], df['Average Waiting Time (s)'], 
                                  s=df['Total Trips']/10, alpha=0.7, c=range(len(df)), cmap='viridis')
        axes[0,0].set_xlabel('Average Travel Time (s)')
        axes[0,0].set_ylabel('Average Waiting Time (s)')
        axes[0,0].set_title('Travel Time vs Waiting Time\n(Bubble size = Trip count)')
        
        # Add scenario labels
        for i, scenario in enumerate(df['Scenario']):
            axes[0,0].annotate(scenario, (df.iloc[i]['Average Travel Time (s)'], 
                                        df.iloc[i]['Average Waiting Time (s)']),
                             xytext=(5, 5), textcoords='offset points', fontsize=8)
        
        # Plot 2: Average Speed Comparison
        bars = axes[0,1].bar(df['Scenario'], df['Average Speed (m/s)'])
        axes[0,1].set_title('Average Speed Comparison')
        axes[0,1].set_ylabel('Average Speed (m/s)')
        axes[0,1].tick_params(axis='x', rotation=45)
        
        # Plot 3: Travel Time with Error Bars
        axes[1,0].errorbar(df['Scenario'], df['Average Travel Time (s)'], 
                          yerr=df['Std Travel Time (s)'], fmt='o-', capsize=5, linewidth=2)
        axes[1,0].set_title('Travel Time with Standard Deviation')
        axes[1,0].set_ylabel('Travel Time (s)')
        axes[1,0].tick_params(axis='x', rotation=45)
        axes[1,0].grid(True, alpha=0.3)
        
        # Plot 4: Performance Improvement
        baseline_time = df[df['Scenario'] == 'Baseline']['Average Travel Time (s)'].iloc[0]
        improvement = [(baseline_time - time) / baseline_time * 100 
                      for time in df['Average Travel Time (s)']]
        
        colors = ['red' if x < 0 else 'green' for x in improvement]
        bars = axes[1,1].bar(df['Scenario'], improvement, color=colors, alpha=0.7)
        axes[1,1].set_title('Travel Time Improvement vs Baseline (%)')
        axes[1,1].set_ylabel('Improvement (%)')
        axes[1,1].tick_params(axis='x', rotation=45)
        axes[1,1].axhline(y=0, color='black', linestyle='-', alpha=0.3)
        
        # Add value labels
        for bar, value in zip(bars, improvement):
            axes[1,1].text(bar.get_x() + bar.get_width()/2, bar.get_height() + (1 if value > 0 else -3),
                          f'{value:.1f}%', ha='center', va='bottom' if value > 0 else 'top')
        
        plt.tight_layout()
        plt.savefig('analysis_results/comprehensive_comparison.png', dpi=300, bbox_inches='tight')
        plt.show()
    
    def generate_report(self) -> None:
        """Generate a summary report of the analysis."""
        df = self.create_comparison_dataframe()
        
        if df.empty:
            logger.warning("No data available for report generation")
            return
        
        with open('analysis_results/analysis_report.txt', 'w') as f:
            f.write("SUMO Scenario Analysis Report\n")
            f.write("=" * 40 + "\n")
            f.write(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            
            f.write("Scenario Summary:\n")
            f.write("-" * 20 + "\n")
            for _, row in df.iterrows():
                f.write(f"Scenario: {row['Scenario']}\n")
                f.write(f"  - Average Travel Time: {row['Average Travel Time (s)']:.2f} seconds\n")
                f.write(f"  - Standard Deviation: {row['Std Travel Time (s)']:.2f} seconds\n")
                f.write(f"  - Average Waiting Time: {row['Average Waiting Time (s)']:.2f} seconds\n")
                f.write(f"  - Total Trips: {row['Total Trips']}\n")
                f.write(f"  - Average Speed: {row['Average Speed (m/s)']:.2f} m/s\n")
                f.write(f"  - Average Route Length: {row['Average Route Length (m)']:.2f} m\n\n")
            
            # Find best and worst scenarios
            best_scenario = df.loc[df['Average Travel Time (s)'].idxmin()]
            worst_scenario = df.loc[df['Average Travel Time (s)'].idxmax()]
            
            f.write("Key Findings:\n")
            f.write("-" * 15 + "\n")
            f.write(f"Best performing scenario: {best_scenario['Scenario']} ")
            f.write(f"({best_scenario['Average Travel Time (s)']:.2f}s)\n")
            f.write(f"Worst performing scenario: {worst_scenario['Scenario']} ")
            f.write(f"({worst_scenario['Average Travel Time (s)']:.2f}s)\n")
            
            improvement = ((worst_scenario['Average Travel Time (s)'] - 
                          best_scenario['Average Travel Time (s)']) / 
                         worst_scenario['Average Travel Time (s)'] * 100)
            f.write(f"Maximum improvement potential: {improvement:.1f}%\n")
        
        # Save DataFrame as CSV
        df.to_csv('analysis_results/scenario_comparison.csv', index=False)
        
        logger.info("Report generated: analysis_results/analysis_report.txt")
        logger.info("CSV data saved: analysis_results/scenario_comparison.csv")
    
    def run_complete_analysis(self) -> None:
        """Run the complete analysis pipeline."""
        logger.info("Starting complete SUMO scenario analysis...")
        
        # Run all scenarios
        self.run_all_scenarios()
        
        if not self.results:
            logger.error("No successful scenarios to analyze!")
            return
        
        # Generate visualizations
        self.plot_travel_time_comparison()
        self.plot_comprehensive_comparison()
        
        # Generate report
        self.generate_report()
        
        logger.info(f"Analysis complete! Results saved in: analysis_results/")
        
        # Print summary
        df = self.create_comparison_dataframe()
        print("\n" + "="*50)
        print("ANALYSIS SUMMARY")
        print("="*50)
        print(df.to_string(index=False))


def main():
    """Main function to run the analysis."""
    
    print("SUMO Multi-Scenario Analysis")
    print("="*40)
    
    # Create analyzer instance
    analyzer = SUMOScenarioAnalyzer()
    
    # Run complete analysis
    analyzer.run_complete_analysis()


if __name__ == "__main__":
    main()