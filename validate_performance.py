#!/usr/bin/env python3
"""
Performance Validation Script
Compare baseline vs optimized simulation performance
"""

import traci
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import xml.etree.ElementTree as ET
import json
from pathlib import Path
from datetime import datetime
import argparse
from typing import Dict

class PerformanceValidator:
    def __init__(self):
        """Initialize performance validator"""
        self.baseline_results = {}
        self.optimized_results = {}
        self.comparison_results = {}
    
    def run_simulation(self, config_file: str, output_prefix: str = "", 
                      simulation_time: int = 3600) -> Dict:
        """Run simulation and collect performance metrics"""
        
        print(f"🚀 Running simulation: {config_file}")
        
        # SUMO command
        sumo_cmd = [
            "sumo", "-c", config_file,
            "--no-step-log", "--no-warnings",
            "--tripinfo-output", f"{output_prefix}tripinfo.xml",
            "--summary-output", f"{output_prefix}summary.xml",
            "--queue-output", f"{output_prefix}queue.xml",
            "--statistic-output", f"{output_prefix}statistics.xml"
        ]
        
        # Metrics collection
        metrics = {
            'travel_times': [],
            'waiting_times': [],
            'speeds': [],
            'time_losses': [],
            'route_volumes': {},
            'queue_lengths': [],
            'teleports': 0,
            'total_vehicles': 0,
            'completed_vehicles': 0
        }
        
        # Route mapping for volume counting
        route_mapping = {
            "route_south_to_north": "south_to_north",
            "route_north_to_south": "north_to_south", 
            "route_west_to_north": "west_to_north",
            "route_east_to_south": "east_to_south",
            "route_north_to_east": "north_to_east",
            "route_south_to_west": "south_to_west",
            "route_east_to_east": "east_to_east"
        }
        
        # Initialize route volume counters
        for route_name in route_mapping.values():
            metrics['route_volumes'][route_name] = 0
        
        seen_vehicles = set()
        
        try:
            traci.start(sumo_cmd)
            
            step = 0
            while step < simulation_time and traci.simulation.getMinExpectedNumber() > 0:
                traci.simulationStep()
                step += 1
                
                # Collect data every 30 seconds after 300s warmup
                if step > 300 and step % 30 == 0:
                    # Queue lengths at intersection
                    junction_lanes = ["south_to_0_0", "south_to_0_1", "north_to_0_0", "north_to_0_1"]
                    current_queue = 0
                    
                    for lane in junction_lanes:
                        try:
                            waiting_vehicles = traci.lane.getLastStepHaltingNumber(lane)
                            current_queue += waiting_vehicles
                        except:
                            pass
                    
                    metrics['queue_lengths'].append(current_queue)
                
                # Count vehicles by route
                current_vehicles = traci.vehicle.getIDList()
                for veh_id in current_vehicles:
                    if veh_id not in seen_vehicles:
                        seen_vehicles.add(veh_id)
                        try:
                            route_id = traci.vehicle.getRouteID(veh_id)
                            if route_id in route_mapping:
                                metrics['route_volumes'][route_mapping[route_id]] += 1
                        except:
                            pass
                
                metrics['total_vehicles'] = len(seen_vehicles)
            
            # Get teleport count
            metrics['teleports'] = traci.simulation.getEndingTeleportNumber()
            
            traci.close()
            
            # Parse detailed results from XML files
            metrics.update(self.parse_tripinfo_xml(f"{output_prefix}tripinfo.xml"))
            metrics.update(self.parse_summary_xml(f"{output_prefix}summary.xml"))
            
            print(f"✅ Simulation completed: {len(metrics['travel_times'])} vehicles completed")
            
            return metrics
            
        except Exception as e:
            print(f"❌ Simulation failed: {e}")
            if traci.isConnected():
                traci.close()
            return {}
    
    def parse_tripinfo_xml(self, filepath: str) -> Dict:
        """Parse SUMO tripinfo XML output"""
        
        if not Path(filepath).exists():
            return {'travel_times': [], 'waiting_times': [], 'speeds': [], 'time_losses': []}
        
        try:
            tree = ET.parse(filepath)
            root = tree.getroot()
            
            travel_times = []
            waiting_times = []
            speeds = []
            time_losses = []
            
            for trip in root.findall('tripinfo'):
                travel_times.append(float(trip.get('duration', 0)))
                waiting_times.append(float(trip.get('waitingTime', 0)))
                time_losses.append(float(trip.get('timeLoss', 0)))
                
                # Calculate average speed
                duration = float(trip.get('duration', 1))
                route_length = float(trip.get('routeLength', 0))
                if duration > 0:
                    speeds.append(route_length / duration)
                else:
                    speeds.append(0)
            
            return {
                'travel_times': travel_times,
                'waiting_times': waiting_times,
                'speeds': speeds,
                'time_losses': time_losses,
                'completed_vehicles': len(travel_times)
            }
            
        except Exception as e:
            print(f"⚠️  Warning: Could not parse tripinfo file: {e}")
            return {'travel_times': [], 'waiting_times': [], 'speeds': [], 'time_losses': []}
    
    def parse_summary_xml(self, filepath: str) -> Dict:
        """Parse SUMO summary XML output"""
        
        if not Path(filepath).exists():
            return {}
        
        try:
            tree = ET.parse(filepath)
            root = tree.getroot()
            
            # Get final step statistics
            final_step = None
            for step in root.findall('step'):
                final_step = step
            
            if final_step is not None:
                return {
                    'inserted_vehicles': int(final_step.get('inserted', 0)),
                    'running_vehicles': int(final_step.get('running', 0)),
                    'waiting_vehicles': int(final_step.get('waiting', 0))
                }
            
            return {}
            
        except Exception as e:
            print(f"⚠️  Warning: Could not parse summary file: {e}")
            return {}
    
    def calculate_performance_metrics(self, metrics: Dict) -> Dict:
        """Calculate aggregated performance metrics"""
        
        if not metrics['travel_times']:
            return {}
        
        performance = {
            # Time-based metrics
            'avg_travel_time': np.mean(metrics['travel_times']),
            'std_travel_time': np.std(metrics['travel_times']),
            'avg_waiting_time': np.mean(metrics['waiting_times']),
            'std_waiting_time': np.std(metrics['waiting_times']),
            'avg_time_loss': np.mean(metrics['time_losses']),
            'total_time_loss': np.sum(metrics['time_losses']),
            
            # Speed metrics
            'avg_speed': np.mean(metrics['speeds']),
            'std_speed': np.std(metrics['speeds']),
            
            # Queue metrics
            'avg_queue_length': np.mean(metrics['queue_lengths']) if metrics['queue_lengths'] else 0,
            'max_queue_length': max(metrics['queue_lengths']) if metrics['queue_lengths'] else 0,
            
            # Volume metrics
            'total_completed': metrics['completed_vehicles'],
            'total_inserted': metrics.get('inserted_vehicles', 0),
            'completion_rate': metrics['completed_vehicles'] / max(1, metrics.get('inserted_vehicles', 1)),
            
            # Reliability metrics  
            'teleports': metrics['teleports'],
            'teleport_rate': metrics['teleports'] / max(1, metrics['total_vehicles'])
        }
        
        # Add volume-specific metrics
        for route, volume in metrics['route_volumes'].items():
            performance[f'volume_{route}'] = volume
        
        return performance
    
    def compare_performance(self, baseline: Dict, optimized: Dict) -> Dict:
        """Compare baseline vs optimized performance"""
        
        comparison = {}
        
        # Calculate improvements (negative means better for time-based metrics)
        time_metrics = ['avg_travel_time', 'avg_waiting_time', 'avg_time_loss', 'total_time_loss']
        speed_metrics = ['avg_speed']
        queue_metrics = ['avg_queue_length', 'max_queue_length']
        volume_metrics = [k for k in baseline.keys() if k.startswith('volume_')]
        
        for metric in time_metrics + queue_metrics:
            if metric in baseline and metric in optimized:
                baseline_val = baseline[metric]
                optimized_val = optimized[metric]
                
                if baseline_val > 0:
                    improvement = ((baseline_val - optimized_val) / baseline_val) * 100
                    comparison[f'{metric}_improvement_pct'] = improvement
                    comparison[f'{metric}_baseline'] = baseline_val
                    comparison[f'{metric}_optimized'] = optimized_val
        
        for metric in speed_metrics:
            if metric in baseline and metric in optimized:
                baseline_val = baseline[metric]
                optimized_val = optimized[metric]
                
                if baseline_val > 0:
                    improvement = ((optimized_val - baseline_val) / baseline_val) * 100
                    comparison[f'{metric}_improvement_pct'] = improvement
                    comparison[f'{metric}_baseline'] = baseline_val
                    comparison[f'{metric}_optimized'] = optimized_val
        
        # Volume accuracy comparison
        expected_volumes = {
            'volume_south_to_north': 1890,
            'volume_north_to_south': 2070,
            'volume_west_to_north': 650,
            'volume_east_to_south': 1050,
            'volume_north_to_east': 1200,
            'volume_south_to_west': 650,
            'volume_east_to_east': 250
        }
        
        baseline_volume_error = 0
        optimized_volume_error = 0
        volume_count = 0
        
        for volume_metric, expected in expected_volumes.items():
            if volume_metric in baseline and volume_metric in optimized:
                baseline_error = abs(baseline[volume_metric] - expected) / expected
                optimized_error = abs(optimized[volume_metric] - expected) / expected
                
                baseline_volume_error += baseline_error
                optimized_volume_error += optimized_error
                volume_count += 1
        
        if volume_count > 0:
            comparison['volume_accuracy_baseline'] = 1 - (baseline_volume_error / volume_count)
            comparison['volume_accuracy_optimized'] = 1 - (optimized_volume_error / volume_count)
            comparison['volume_accuracy_improvement_pct'] = (
                (comparison['volume_accuracy_optimized'] - comparison['volume_accuracy_baseline']) * 100
            )
        
        return comparison
    
    def generate_comparison_plots(self, baseline: Dict, optimized: Dict, output_dir: str):
        """Generate comparison plots"""
        
        output_path = Path(output_dir)
        output_path.mkdir(exist_ok=True)
        
        # Set style
        plt.style.use('default')
        sns.set_palette("husl")
        
        # 1. Travel Time Distribution
        if baseline['travel_times'] and optimized['travel_times']:
            fig, ax = plt.subplots(figsize=(12, 6))
            
            ax.hist(baseline['travel_times'], bins=50, alpha=0.7, label='Baseline', density=True)
            ax.hist(optimized['travel_times'], bins=50, alpha=0.7, label='Optimized', density=True)
            
            ax.set_xlabel('Travel Time (seconds)')
            ax.set_ylabel('Density')
            ax.set_title('Travel Time Distribution Comparison')
            ax.legend()
            ax.grid(True, alpha=0.3)
            
            plt.tight_layout()
            plt.savefig(output_path / "travel_time_distribution.png", dpi=300, bbox_inches='tight')
            plt.close()
        
        # 2. Performance Metrics Bar Chart
        metrics_to_plot = ['avg_travel_time', 'avg_waiting_time', 'avg_speed', 'avg_queue_length']
        
        fig, axes = plt.subplots(2, 2, figsize=(15, 12))
        axes = axes.flatten()
        
        for i, metric in enumerate(metrics_to_plot):
            if metric in baseline and metric in optimized:
                values = [baseline[metric], optimized[metric]]
                labels = ['Baseline', 'Optimized']
                colors = ['lightcoral', 'lightgreen']
                
                bars = axes[i].bar(labels, values, color=colors)
                axes[i].set_title(metric.replace('_', ' ').title())
                axes[i].set_ylabel('Value')
                
                # Add value labels on bars
                for bar, value in zip(bars, values):
                    axes[i].text(bar.get_x() + bar.get_width()/2, bar.get_height(),
                               f'{value:.2f}', ha='center', va='bottom')
                
                # Calculate and show improvement
                if baseline[metric] > 0:
                    if metric == 'avg_speed':
                        improvement = ((optimized[metric] - baseline[metric]) / baseline[metric]) * 100
                    else:
                        improvement = ((baseline[metric] - optimized[metric]) / baseline[metric]) * 100
                    
                    color = 'green' if improvement > 0 else 'red'
                    axes[i].text(0.5, 0.95, f'Improvement: {improvement:+.1f}%', 
                               transform=axes[i].transAxes, ha='center', va='top',
                               bbox=dict(boxstyle='round', facecolor=color, alpha=0.3))
        
        plt.tight_layout()
        plt.savefig(output_path / "performance_comparison.png", dpi=300, bbox_inches='tight')
        plt.close()
        
        # 3. Volume Accuracy Comparison
        expected_volumes = {
            'S→N': 1890, 'N→S': 2070, 'W→N': 650, 'E→S': 1050, 
            'N→E': 1200, 'S→W': 650, 'E→E': 250
        }
        
        volume_keys = ['volume_south_to_north', 'volume_north_to_south', 'volume_west_to_north',
                      'volume_east_to_south', 'volume_north_to_east', 'volume_south_to_west', 
                      'volume_east_to_east']
        
        if all(k in baseline and k in optimized for k in volume_keys):
            fig, ax = plt.subplots(figsize=(12, 8))
            
            x = np.arange(len(expected_volumes))
            width = 0.25
            
            expected_vals = list(expected_volumes.values())
            baseline_vals = [baseline[k] for k in volume_keys]
            optimized_vals = [optimized[k] for k in volume_keys]
            
            ax.bar(x - width, expected_vals, width, label='Expected', alpha=0.8)
            ax.bar(x, baseline_vals, width, label='Baseline', alpha=0.8)
            ax.bar(x + width, optimized_vals, width, label='Optimized', alpha=0.8)
            
            ax.set_xlabel('Movement')
            ax.set_ylabel('Vehicles per Hour')
            ax.set_title('Traffic Volume Comparison')
            ax.set_xticks(x)
            ax.set_xticklabels(expected_volumes.keys())
            ax.legend()
            ax.grid(True, alpha=0.3)
            
            plt.tight_layout()
            plt.savefig(output_path / "volume_comparison.png", dpi=300, bbox_inches='tight')
            plt.close()
        
        print(f"📊 Comparison plots saved to: {output_path}")
    
    def generate_validation_report(self, comparison: Dict, output_dir: str):
        """Generate detailed validation report"""
        
        output_path = Path(output_dir)
        output_path.mkdir(exist_ok=True)
        
        report_content = f"""
# Performance Validation Report
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## Executive Summary
This report compares the performance of baseline vs optimized traffic simulation.

## Key Performance Improvements

### Travel Time Performance
"""
        
        if 'avg_travel_time_improvement_pct' in comparison:
            report_content += f"""
- **Average Travel Time**: {comparison['avg_travel_time_improvement_pct']:+.1f}% improvement
  - Baseline: {comparison['avg_travel_time_baseline']:.1f} seconds
  - Optimized: {comparison['avg_travel_time_optimized']:.1f} seconds
"""
        
        if 'avg_waiting_time_improvement_pct' in comparison:
            report_content += f"""
- **Average Waiting Time**: {comparison['avg_waiting_time_improvement_pct']:+.1f}% improvement
  - Baseline: {comparison['avg_waiting_time_baseline']:.1f} seconds
  - Optimized: {comparison['avg_waiting_time_optimized']:.1f} seconds
"""
        
        if 'avg_speed_improvement_pct' in comparison:
            report_content += f"""
### Traffic Flow Performance
- **Average Speed**: {comparison['avg_speed_improvement_pct']:+.1f}% improvement
  - Baseline: {comparison['avg_speed_baseline']:.2f} m/s
  - Optimized: {comparison['avg_speed_optimized']:.2f} m/s
"""
        
        if 'volume_accuracy_improvement_pct' in comparison:
            report_content += f"""
### Volume Accuracy
- **Volume Accuracy**: {comparison['volume_accuracy_improvement_pct']:+.1f}% improvement
  - Baseline: {comparison['volume_accuracy_baseline']:.1%}
  - Optimized: {comparison['volume_accuracy_optimized']:.1%}
"""
        
        report_content += """
## Detailed Metrics

| Metric | Baseline | Optimized | Improvement |
|--------|----------|-----------|-------------|
"""
        
        # Add detailed metrics table
        metrics_shown = []
        for key in comparison.keys():
            if key.endswith('_improvement_pct'):
                base_metric = key.replace('_improvement_pct', '')
                baseline_key = f"{base_metric}_baseline"
                optimized_key = f"{base_metric}_optimized"
                
                if baseline_key in comparison and optimized_key in comparison:
                    metric_name = base_metric.replace('_', ' ').title()
                    baseline_val = comparison[baseline_key]
                    optimized_val = comparison[optimized_key]
                    improvement = comparison[key]
                    
                    report_content += f"| {metric_name} | {baseline_val:.2f} | {optimized_val:.2f} | {improvement:+.1f}% |\n"
                    metrics_shown.append(base_metric)
        
        report_content += f"""

## Analysis Notes
- Positive improvements indicate better performance
- Volume accuracy measures how well simulated volumes match observed traffic data
- Results based on 1-hour simulation runs

## Visualization Files
- `travel_time_distribution.png`: Travel time distributions comparison
- `performance_comparison.png`: Key metrics side-by-side comparison  
- `volume_comparison.png`: Traffic volume accuracy comparison

## Recommendations
"""
        
        # Add recommendations based on results
        if 'avg_travel_time_improvement_pct' in comparison:
            if comparison['avg_travel_time_improvement_pct'] > 10:
                report_content += "✅ Significant travel time improvement achieved - optimization successful!\n"
            elif comparison['avg_travel_time_improvement_pct'] > 0:
                report_content += "✅ Moderate travel time improvement - optimization provides benefits\n"
            else:
                report_content += "⚠️  Travel time increased - review optimization parameters\n"
        
        if 'volume_accuracy_improvement_pct' in comparison:
            if comparison['volume_accuracy_optimized'] > 0.95:
                report_content += "✅ Excellent volume accuracy maintained\n"
            elif comparison['volume_accuracy_optimized'] > 0.90:
                report_content += "✅ Good volume accuracy maintained\n"  
            else:
                report_content += "⚠️  Volume accuracy declined - may need calibration adjustment\n"
        
        # Save report
        report_file = output_path / "validation_report.md"
        with open(report_file, 'w') as f:
            f.write(report_content)
        
        print(f"📄 Validation report saved: {report_file}")

def main():
    """Main execution function"""
    
    parser = argparse.ArgumentParser(description="Validate optimization performance")
    parser.add_argument('--baseline-config', default='simulation.sumocfg', 
                       help='Baseline simulation configuration')
    parser.add_argument('--optimized-config', default='simulation_optimized.sumocfg',
                       help='Optimized simulation configuration')
    parser.add_argument('--output-dir', default='validation_results',
                       help='Output directory for results')
    parser.add_argument('--simulation-time', type=int, default=3600,
                       help='Simulation duration in seconds')
    parser.add_argument('--skip-baseline', action='store_true',
                       help='Skip baseline simulation (use existing results)')
    
    args = parser.parse_args()
    
    print("🔬 PERFORMANCE VALIDATION")
    print("=" * 50)
    
    validator = PerformanceValidator()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(exist_ok=True)
    
    try:
        # Run baseline simulation
        if not args.skip_baseline:
            print("\n1️⃣  Running baseline simulation...")
            baseline_metrics = validator.run_simulation(
                args.baseline_config, 
                str(output_dir / "baseline_"),
                args.simulation_time
            )
            
            if not baseline_metrics:
                print("❌ Baseline simulation failed!")
                return 1
            
            validator.baseline_results = validator.calculate_performance_metrics(baseline_metrics)
            
            # Save baseline results
            with open(output_dir / "baseline_results.json", 'w') as f:
                json.dump(validator.baseline_results, f, indent=2)
        else:
            # Load existing baseline results
            baseline_file = output_dir / "baseline_results.json"
            if baseline_file.exists():
                with open(baseline_file, 'r') as f:
                    validator.baseline_results = json.load(f)
                print("✅ Loaded existing baseline results")
            else:
                print("❌ No existing baseline results found!")
                return 1
        
        # Run optimized simulation
        print("\n2️⃣  Running optimized simulation...")
        optimized_metrics = validator.run_simulation(
            args.optimized_config,
            str(output_dir / "optimized_"),  
            args.simulation_time
        )
        
        if not optimized_metrics:
            print("❌ Optimized simulation failed!")
            return 1
        
        validator.optimized_results = validator.calculate_performance_metrics(optimized_metrics)
        
        # Save optimized results
        with open(output_dir / "optimized_results.json", 'w') as f:
            json.dump(validator.optimized_results, f, indent=2)
        
        # Compare performance
        print("\n3️⃣  Comparing performance...")
        validator.comparison_results = validator.compare_performance(
            validator.baseline_results,
            validator.optimized_results
        )
        
        # Save comparison results
        with open(output_dir / "comparison_results.json", 'w') as f:
            json.dump(validator.comparison_results, f, indent=2)
        
        # Generate visualizations
        print("\n4️⃣  Generating comparison plots...")
        validator.generate_comparison_plots(
            baseline_metrics,
            optimized_metrics, 
            str(output_dir)
        )
        
        # Generate report
        print("\n5️⃣  Generating validation report...")
        validator.generate_validation_report(
            validator.comparison_results,
            str(output_dir)
        )
        
        # Print summary
        print("\n" + "=" * 50)
        print("📊 VALIDATION RESULTS SUMMARY")
        print("=" * 50)
        
        if 'avg_travel_time_improvement_pct' in validator.comparison_results:
            print(f"🚗 Travel Time: {validator.comparison_results['avg_travel_time_improvement_pct']:+.1f}% improvement")
        
        if 'avg_waiting_time_improvement_pct' in validator.comparison_results:
            print(f"⏱️  Waiting Time: {validator.comparison_results['avg_waiting_time_improvement_pct']:+.1f}% improvement")
        
        if 'avg_speed_improvement_pct' in validator.comparison_results:
            print(f"🏃‍♂️ Speed: {validator.comparison_results['avg_speed_improvement_pct']:+.1f}% improvement")
        
        if 'volume_accuracy_optimized' in validator.comparison_results:
            print(f"📈 Volume Accuracy: {validator.comparison_results['volume_accuracy_optimized']:.1%}")
        
        print(f"\n📁 Results saved in: {output_dir}")
        print(f"📄 View report: {output_dir}/validation_report.md")
        print(f"📊 View plots: {output_dir}/*.png")
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Validation failed: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    import sys
    sys.exit(main())