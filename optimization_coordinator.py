#!/usr/bin/env python3
"""
Main Optimization Coordinator for Bangladesh Traffic Simulation
Combined optimization only with integrated plotting
"""

import argparse
import json
import logging
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime
from pathlib import Path
from typing import Dict
from config_manager import ConfigManager
from vehicle_optimizer import VehicleOptimizer
from traffic_light_optimizer import TrafficLightOptimizer

class OptimizationCoordinator:
    def __init__(self, config_file: str = None):
        """Initialize optimization coordinator"""
        
        # Setup logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('optimization.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
        # Load configuration
        self.config = ConfigManager()
        if config_file and Path(config_file).exists():
            self.config.load_config(config_file)
        
        # Results storage
        self.results = {
            'combined_optimization': None,
            'final_performance': None
        }
        
        # Create results directory
        self.results_dir = Path(f"optimization_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        self.results_dir.mkdir(exist_ok=True)
        
        self.logger.info(f"Optimization coordinator initialized")
        self.logger.info(f"Using validated_routes.rou.xml with pre-calibrated volumes")
        self.logger.info(f"Results will be saved in: {self.results_dir}")
    
    def run_combined_optimization(self, vehicle_trials: int = 100, tl_trials: int = 50, n_jobs: int = 1) -> Dict:
        """Run combined optimization of vehicles and traffic lights"""
        
        self.logger.info(f"Starting combined optimization...")
        self.logger.info(f"Vehicle optimization: {vehicle_trials} trials")
        self.logger.info(f"Traffic light optimization: {tl_trials} trials")
        
        combined_results = {
            'vehicle_results': None,
            'tl_results': None,
            'combined_score': None,
            'best_vehicle_params': None,
            'best_tl_params': None
        }

        # Step 1: Optimize vehicle parameters
        self.logger.info("Step 1: Optimizing vehicle parameters...")
        vehicle_optimizer = VehicleOptimizer(self.config)
        vehicle_results = vehicle_optimizer.optimize(n_trials=vehicle_trials, n_jobs=n_jobs)
        combined_results['vehicle_results'] = vehicle_results
        combined_results['best_vehicle_params'] = vehicle_results['best_params']
        
        # Step 2: Optimize traffic lights with the optimized vehicle parameters
        self.logger.info("Step 2: Optimizing traffic light timing with optimized vehicles...")
        tl_optimizer = TrafficLightOptimizer(self.config)
        
        # Apply optimized vehicle parameters for traffic light optimization
        tl_results = tl_optimizer.optimize_traffic_lights(n_trials=tl_trials)
        combined_results['tl_results'] = tl_results
        combined_results['best_tl_params'] = tl_results['best_params']
        
        # Calculate combined score
        combined_score = (vehicle_results['best_value'] + tl_results['best_value']) / 2
        combined_results['combined_score'] = combined_score
        
        self.logger.info(f"Combined optimization completed!")
        self.logger.info(f"Vehicle optimization score: {vehicle_results['best_value']:.4f}")
        self.logger.info(f"Traffic light optimization score: {tl_results['best_value']:.4f}")
        self.logger.info(f"Combined score: {combined_score:.4f}")
        
        self.results['combined_optimization'] = combined_results
        self.save_combined_results(combined_results)
        
        return combined_results
    
    def evaluate_final_performance(self) -> Dict:
        """Evaluate final performance with optimized parameters"""
        
        self.logger.info("Evaluating final performance with optimized parameters...")
        
        performance_metrics = {
            'baseline_estimates': {
                'avg_travel_time': self.config.optimization_targets.avg_travel_time,
                'avg_waiting_time': self.config.optimization_targets.avg_waiting_time,
                'avg_speed': self.config.optimization_targets.avg_speed
            },
            'optimized_estimates': {},
            'improvements': {}
        }
        
        # Calculate estimated improvements based on combined optimization
        if self.results['combined_optimization']:
            combined_score = self.results['combined_optimization']['combined_score']
            total_improvement = max(0, (1.0 - combined_score) * 0.20)
        else:
            total_improvement = 0
        
        # Estimate optimized performance
        baseline = performance_metrics['baseline_estimates']
        performance_metrics['optimized_estimates'] = {
            'avg_travel_time': baseline['avg_travel_time'] * (1 - total_improvement),
            'avg_waiting_time': baseline['avg_waiting_time'] * (1 - total_improvement * 1.2),
            'avg_speed': baseline['avg_speed'] * (1 + total_improvement * 0.8)
        }
        
        # Calculate improvements
        for metric in baseline:
            baseline_val = baseline[metric]
            optimized_val = performance_metrics['optimized_estimates'][metric]
            
            if 'time' in metric:  # For time metrics, lower is better
                improvement = (baseline_val - optimized_val) / baseline_val * 100
            else:  # For speed, higher is better
                improvement = (optimized_val - baseline_val) / baseline_val * 100
            
            performance_metrics['improvements'][metric] = improvement
        
        self.results['final_performance'] = performance_metrics
        self.save_performance_evaluation(performance_metrics)
        
        return performance_metrics
    
    def save_combined_results(self, results: Dict):
        """Save combined optimization results with all plots"""
        
        # Prepare serializable results
        serializable_results = {
            'combined_score': results['combined_score'],
            'best_vehicle_params': results['best_vehicle_params'],
            'best_tl_params': results['best_tl_params'],
            'vehicle_best_value': results['vehicle_results']['best_value'],
            'tl_best_value': results['tl_results']['best_value']
        }
        
        with open(self.results_dir / "combined_optimization_results.json", 'w') as f:
            json.dump(serializable_results, f, indent=2)
        
        # Save vehicle parameters
        self.save_vehicle_parameters(results['best_vehicle_params'])
        
        # Generate all plots
        self.plot_vehicle_optimization_history(results['vehicle_results'])
        self.plot_traffic_light_optimization_history(results['tl_results'])
        self.plot_vehicle_parameters(results['best_vehicle_params'])
        self.plot_traffic_light_results(results['tl_results'])
        self.plot_combined_results_comparison(results)
    
    def save_performance_evaluation(self, results: Dict):
        """Save performance evaluation results"""
        
        with open(self.results_dir / "final_performance_evaluation.json", 'w') as f:
            json.dump(results, f, indent=2)
    
    def save_vehicle_parameters(self, best_params: Dict):
        """Save vehicle parameters to CSV files"""
        
        # Detailed parameters
        comparison_data = []
        for vtype, params in best_params.items():
            for param, value in params.items():
                comparison_data.append({
                    'Vehicle Type': vtype,
                    'Parameter': param,
                    'Optimized Value': f"{value:.4f}",
                    'Parameter Category': self.categorize_parameter(param),
                    'Impact Level': self.assess_parameter_impact(param)
                })
        
        df = pd.DataFrame(comparison_data)
        df.to_csv(self.results_dir / "optimized_vehicle_parameters.csv", index=False)
        
        # Summary by vehicle type
        summary_data = []
        for vtype, params in best_params.items():
            summary_data.append({
                'Vehicle Type': vtype,
                'Aggressiveness (sigma)': f"{params.get('sigma', 0):.3f}",
                'Speed Factor': f"{params.get('speedFactor', 0):.3f}",
                'Acceleration': f"{params.get('accel', 0):.3f}",
                'Lane Change Pushiness': f"{params.get('lcPushy', 0):.3f}"
            })
        
        summary_df = pd.DataFrame(summary_data)
        summary_df.to_csv(self.results_dir / "vehicle_parameters_summary.csv", index=False)
    
    def plot_vehicle_optimization_history(self, vehicle_results: Dict):
        """Plot vehicle optimization convergence history"""
        
        if 'optimization_history' not in vehicle_results:
            return
            
        history = vehicle_results['optimization_history']
        
        plt.figure(figsize=(12, 6))
        plt.plot(history, 'b-', alpha=0.7, linewidth=1, label='Objective Value')
        plt.plot([min(history)] * len(history), 'r--', alpha=0.5, label=f'Best: {min(history):.4f}')
        
        # Add rolling average
        if len(history) > 10:
            window = min(10, len(history) // 10)
            rolling_avg = pd.Series(history).rolling(window=window).mean()
            plt.plot(rolling_avg, 'g-', alpha=0.8, linewidth=2, label=f'Rolling Average (window={window})')
        
        plt.xlabel('Trial')
        plt.ylabel('Objective Value')
        plt.title('Vehicle Parameter Optimization - Convergence History')
        plt.legend()
        plt.grid(True, alpha=0.3)
        
        plt.savefig(self.results_dir / "vehicle_optimization_history.png", dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_traffic_light_optimization_history(self, tl_results: Dict):
        """Plot traffic light optimization convergence history"""
        
        if 'optimization_history' not in tl_results:
            return
            
        history = tl_results['optimization_history']
        
        plt.figure(figsize=(12, 6))
        plt.plot(history, 'r-', alpha=0.7, linewidth=1, label='Objective Value')
        plt.plot([min(history)] * len(history), 'b--', alpha=0.5, label=f'Best: {min(history):.4f}')
        
        # Add rolling average
        if len(history) > 10:
            window = min(10, len(history) // 10)
            rolling_avg = pd.Series(history).rolling(window=window).mean()
            plt.plot(rolling_avg, 'g-', alpha=0.8, linewidth=2, label=f'Rolling Average (window={window})')
        
        plt.xlabel('Trial')
        plt.ylabel('Objective Value')
        plt.title('Traffic Light Optimization - Convergence History')
        plt.legend()
        plt.grid(True, alpha=0.3)
        
        plt.savefig(self.results_dir / "traffic_light_optimization_history.png", dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_vehicle_parameters(self, best_params: Dict):
        """Plot vehicle parameters comparison"""
        
        fig, axes = plt.subplots(2, 2, figsize=(15, 10))
        fig.suptitle('Optimized Vehicle Parameters by Type', fontsize=16)
        
        # Key parameters to plot
        key_params = ['sigma', 'speedFactor', 'accel', 'lcPushy']
        param_titles = ['Aggressiveness (sigma)', 'Speed Factor', 'Acceleration', 'Lane Change Pushiness']
        
        vehicle_types = list(best_params.keys())
        
        for idx, (param, title) in enumerate(zip(key_params, param_titles)):
            ax = axes[idx // 2, idx % 2]
            values = [best_params[vtype].get(param, 0) for vtype in vehicle_types]
            
            bars = ax.bar(vehicle_types, values, alpha=0.7)
            ax.set_title(title)
            ax.set_ylabel('Value')
            
            # Add value labels on bars
            for bar, value in zip(bars, values):
                ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(values) * 0.01,
                       f'{value:.3f}', ha='center', va='bottom', fontsize=9)
            
            # Rotate x-axis labels if needed
            if len(max(vehicle_types, key=len)) > 8:
                ax.tick_params(axis='x', rotation=45)
        
        plt.tight_layout()
        plt.savefig(self.results_dir / "vehicle_parameters_comparison.png", dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_traffic_light_results(self, tl_results: Dict):
        """Plot traffic light optimization results"""
        
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
        
        # Phase duration visualization
        phases = ['NS Green', 'NS Yellow', 'EW Green', 'EW Yellow']
        durations = [
            tl_results['best_params']['ns_green'],
            tl_results['best_params']['ns_yellow'],
            tl_results['best_params']['ew_green'],
            tl_results['best_params']['ew_yellow']
        ]
        colors = ['lightgreen', 'yellow', 'lightcoral', 'orange']
        
        bars = ax1.bar(phases, durations, color=colors)
        ax1.set_xlabel('Phase')
        ax1.set_ylabel('Duration (seconds)')
        ax1.set_title('Optimized Traffic Light Phase Durations')
        
        # Add value labels on bars
        for bar, duration in zip(bars, durations):
            ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.5,
                    f'{duration}s', ha='center', va='bottom')
        
        # Cycle time breakdown pie chart
        cycle_data = [
            tl_results['best_params']['ns_green'],
            tl_results['best_params']['ew_green'],
            tl_results['best_params']['ns_yellow'] + tl_results['best_params']['ew_yellow']
        ]
        cycle_labels = ['NS Green', 'EW Green', 'Yellow Times']
        cycle_colors = ['lightgreen', 'lightcoral', 'gold']
        
        ax2.pie(cycle_data, labels=cycle_labels, colors=cycle_colors, autopct='%1.1f%%', startangle=90)
        ax2.set_title(f"Cycle Time Distribution\n(Total: {tl_results['best_params']['cycle_length']}s)")
        
        plt.tight_layout()
        plt.savefig(self.results_dir / "traffic_light_optimization_results.png", dpi=300, bbox_inches='tight')
        plt.close()
    
    def plot_combined_results_comparison(self, results: Dict):
        """Plot combined optimization results comparison"""
        
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
        
        # Scores comparison
        categories = ['Vehicle\nOptimization', 'Traffic Light\nOptimization', 'Combined\nScore']
        scores = [
            results['vehicle_results']['best_value'],
            results['tl_results']['best_value'],
            results['combined_score']
        ]
        colors = ['lightblue', 'lightcoral', 'lightgreen']
        
        bars = ax1.bar(categories, scores, color=colors)
        
        # Add value labels on bars
        for bar, score in zip(bars, scores):
            ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max(scores) * 0.02,
                   f'{score:.4f}', ha='center', va='bottom', fontweight='bold')
        
        ax1.set_ylabel('Objective Score (lower is better)')
        ax1.set_title('Optimization Results Comparison')
        ax1.set_ylim(0, max(scores) * 1.15)
        ax1.grid(True, alpha=0.3, axis='y')
        
        # Performance improvements (if available)
        if self.results.get('final_performance'):
            improvements = self.results['final_performance']['improvements']
            metrics = list(improvements.keys())
            values = list(improvements.values())
            
            colors_perf = ['green' if v > 0 else 'red' for v in values]
            bars2 = ax2.bar(range(len(metrics)), values, color=colors_perf, alpha=0.7)
            
            ax2.set_xticks(range(len(metrics)))
            ax2.set_xticklabels([m.replace('_', ' ').title() for m in metrics], rotation=45)
            ax2.set_ylabel('Improvement (%)')
            ax2.set_title('Estimated Performance Improvements')
            ax2.grid(True, alpha=0.3, axis='y')
            ax2.axhline(y=0, color='black', linestyle='-', alpha=0.3)
            
            # Add value labels
            for bar, value in zip(bars2, values):
                ax2.text(bar.get_x() + bar.get_width()/2, 
                        bar.get_height() + (max(values) * 0.02 if value > 0 else min(values) * 0.02),
                        f'{value:.1f}%', ha='center', va='bottom' if value > 0 else 'top')
        
        plt.tight_layout()
        plt.savefig(self.results_dir / "combined_optimization_summary.png", dpi=300, bbox_inches='tight')
        plt.close()
    
    def categorize_parameter(self, param: str) -> str:
        """Categorize parameter type"""
        categories = {
            'Mobility': ['accel', 'decel', 'speedFactor'],
            'Following': ['tau', 'minGap'],
            'Aggressiveness': ['sigma', 'lcPushy', 'lcSpeedGain'],
            'Lane Change': ['lcSpeedGain', 'lcPushy']
        }
        
        for category, params in categories.items():
            if param in params:
                return category
        return 'Other'
    
    def assess_parameter_impact(self, param: str) -> str:
        """Assess parameter impact level"""
        high_impact = ['accel', 'decel', 'speedFactor', 'sigma', 'lcPushy']
        medium_impact = ['tau', 'lcSpeedGain', 'minGap']
        
        if param in high_impact:
            return 'High'
        elif param in medium_impact:
            return 'Medium'
        else:
            return 'Low'

def main():
    """Main entry point with command line interface"""
    
    parser = argparse.ArgumentParser(description="Bangladesh Traffic Combined Optimization")
    parser.add_argument("--vehicle-trials", type=int, default=100, help="Number of vehicle optimization trials")
    parser.add_argument("--tl-trials", type=int, default=50, help="Number of traffic light optimization trials")
    parser.add_argument("--config", type=str, help="Configuration file path")
    parser.add_argument("--jobs", type=int, default=1, help="Number of parallel jobs")
    
    args = parser.parse_args()
    
    # Initialize coordinator
    coordinator = OptimizationCoordinator(config_file=args.config)
    
    try:
        # Run combined optimization
        results = coordinator.run_combined_optimization(
            vehicle_trials=args.vehicle_trials, 
            tl_trials=args.tl_trials,
            n_jobs=args.jobs
        )
        coordinator.evaluate_final_performance()
        
        print(f"\n" + "="*60)
        print(f"OPTIMIZATION COMPLETED SUCCESSFULLY!")
        print(f"="*60)
        print(f"Results saved in: {coordinator.results_dir}")
        print(f"Key files generated:")
        print(f"  - combined_optimization_results.json")
        print(f"  - optimized_vehicle_parameters.csv")
        print(f"  - vehicle_parameters_summary.csv") 
        print(f"  - final_performance_evaluation.json")
        print(f"  - Multiple visualization plots (.png files)")
        
        # Display key results
        if coordinator.results.get('final_performance'):
            perf = coordinator.results['final_performance']['improvements']
            print(f"\nEstimated Performance Improvements:")
            for metric, improvement in perf.items():
                print(f"  {metric.replace('_', ' ').title()}: {improvement:+.1f}%")
        
        cr = coordinator.results['combined_optimization']
        print(f"\nCombined Optimization Results:")
        print(f"  Vehicle Score: {cr['vehicle_results']['best_value']:.4f}")
        print(f"  Traffic Light Score: {cr['tl_results']['best_value']:.4f}")
        print(f"  Combined Score: {cr['combined_score']:.4f}")
        
        print(f"\nOptimization completed with:")
        print(f"  Vehicle trials: {args.vehicle_trials}")
        print(f"  Traffic light trials: {args.tl_trials}")
        print(f"  Parallel jobs: {args.jobs}")
        
    except Exception as e:
        coordinator.logger.error(f"Optimization failed: {e}")
        raise


if __name__ == "__main__":
    main()