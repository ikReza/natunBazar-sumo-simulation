#!/usr/bin/env python3
"""
Vehicle Parameter Optimizer for Bangladesh Traffic Simulation
Uses validated_routes.rou.xml with pre-calibrated volumes
Focuses on optimizing mobility and behavioral parameters
"""

import optuna
import numpy as np
import traci
import xml.etree.ElementTree as ET
from typing import Dict, List
from dataclasses import dataclass
import os
from pathlib import Path
import logging
from config_manager import ConfigManager

@dataclass
class SimulationResults:
    """Store simulation performance metrics"""
    avg_travel_time: float
    avg_waiting_time: float
    avg_speed: float
    total_time_loss: float
    teleports: int
    convergence_time: float
    throughput: int

class VehicleOptimizer:
    def __init__(self, config_manager: ConfigManager, sumo_config: str = "sumo_files/temp_simulation.sumocfg"):
        self.config = config_manager
        self.sumo_config = sumo_config
        self.simulation_time = 3600  # 1 hour
        self.warmup_time = 300      # 5 minutes warmup
        self.output_dir = Path("optimization")
        self.output_dir.mkdir(exist_ok=True)
        
        # Setup logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Track best parameters
        self.best_params = None
        self.best_score = float('inf')
        self.best_params_file = self.output_dir / "vehicle_best_params.json"
        self.load_best_params()
    def save_best_params(self):
        """Save best parameters to JSON file"""
        if self.best_params is not None:
            with open(self.best_params_file, "w") as f:
                import json
                json.dump(self.best_params, f, indent=2)

    def load_best_params(self):
        """Load best parameters from JSON file if exists"""
        import json
        if self.best_params_file.exists():
            try:
                with open(self.best_params_file, "r") as f:
                    self.best_params = json.load(f)
            except Exception as e:
                self.logger.warning(f"Failed to load best params: {e}")
        
        self.logger.info("Vehicle optimizer initialized with validated volumes")
        
    def suggest_vehicle_parameters(self, trial: optuna.Trial, vehicle_type: str) -> Dict[str, float]:
        """Suggest parameters for a specific vehicle type using Bangladesh-calibrated bounds"""
        if vehicle_type not in self.config.vehicle_param_bounds:
            raise ValueError(f"Unknown vehicle type: {vehicle_type}")
        
        bounds = self.config.vehicle_param_bounds[vehicle_type]
        params = {}
        
        # Core mobility parameters (most impact on traffic flow)
        params['accel'] = trial.suggest_float(f'{vehicle_type}_accel', *bounds['accel'])
        params['decel'] = trial.suggest_float(f'{vehicle_type}_decel', *bounds['decel'])
        params['speedFactor'] = trial.suggest_float(f'{vehicle_type}_speedFactor', *bounds['speedFactor'])
        params['tau'] = trial.suggest_float(f'{vehicle_type}_tau', *bounds['tau'])
        
        # Aggressiveness parameters (key for Bangladesh traffic)
        params['sigma'] = trial.suggest_float(f'{vehicle_type}_sigma', *bounds['sigma'])
        params['lcSpeedGain'] = trial.suggest_float(f'{vehicle_type}_lcSpeedGain', *bounds['lcSpeedGain'])
        params['lcPushy'] = trial.suggest_float(f'{vehicle_type}_lcPushy', *bounds['lcPushy'])
        params['minGap'] = trial.suggest_float(f'{vehicle_type}_minGap', *bounds['minGap'])
        
        return params
    
    def apply_vehicle_parameters(self, vehicle_params: Dict[str, Dict[str, float]]):
        """Apply parameters to vehicle types in running SUMO simulation"""
        for vtype, params in vehicle_params.items():
            try:
                # Apply core parameters
                traci.vehicletype.setParameter(vtype, "accel", str(params['accel']))
                traci.vehicletype.setParameter(vtype, "decel", str(params['decel']))
                traci.vehicletype.setParameter(vtype, "speedFactor", str(params['speedFactor']))
                traci.vehicletype.setParameter(vtype, "tau", str(params['tau']))
                traci.vehicletype.setParameter(vtype, "sigma", str(params['sigma']))
                
                # Apply lane change parameters
                traci.vehicletype.setParameter(vtype, "laneChangeModel", "LC2013")
                traci.vehicletype.setParameter(vtype, "lcSpeedGain", str(params['lcSpeedGain']))
                traci.vehicletype.setParameter(vtype, "lcPushy", str(params['lcPushy']))
                traci.vehicletype.setParameter(vtype, "minGap", str(params['minGap']))
                
                # Bangladesh-specific aggressive parameters
                traci.vehicletype.setParameter(vtype, "jmIgnoreFoeProb", str(min(0.4, params['sigma'])))
                traci.vehicletype.setParameter(vtype, "lcAssertive", str(params['lcPushy']))
                traci.vehicletype.setParameter(vtype, "lcImpatience", str(params['lcSpeedGain'] * 0.5))
                
                self.logger.debug(f"Applied parameters to {vtype}")
                
            except Exception as e:
                self.logger.warning(f"Failed to apply parameters to {vtype}: {e}")
    
    def run_simulation_with_params(self, vehicle_params: Dict[str, Dict[str, float]], 
                                 trial_number: int = 0) -> SimulationResults:
        """Run SUMO simulation with given vehicle parameters using validated_routes.rou.xml"""
        
        trip_info_file = self.output_dir / f"tripinfo_{trial_number}.xml"
        summary_file = self.output_dir / f"summary_{trial_number}.xml"
        
        # Use different random seed for each trial
        sumo_cmd = [
            "sumo", "-c", self.sumo_config,
            "--seed", str(trial_number),
            "--no-step-log", "--no-warnings",
            "--tripinfo-output", str(trip_info_file),
            "--summary-output", str(summary_file),
            "--time-to-teleport", "300",
            "--route-files", "sumo_files/routes_calibrated.rou.xml"
        ]
        
        try:
            traci.start(sumo_cmd)
            
            # Apply vehicle parameters
            self.apply_vehicle_parameters(vehicle_params)
            
            # Collections for metrics
            travel_times = []
            waiting_times = []
            speeds = []
            time_losses = []
            throughput_count = 0
            seen_vehicles = set()
            
            # Run simulation
            step = 0
            while step < self.simulation_time and traci.simulation.getMinExpectedNumber() > 0:
                traci.simulationStep()
                step += 1
                
                # Collect vehicle data (after warmup)
                if step > self.warmup_time:
                    current_vehicles = traci.vehicle.getIDList()
                    throughput_count += len(current_vehicles)
                    
                    # Sample vehicle performance periodically
                    if step % 60 == 0:  # Every minute
                        for veh_id in current_vehicles:
                            if veh_id not in seen_vehicles:
                                seen_vehicles.add(veh_id)
                                
                                # Get individual vehicle metrics
                                try:
                                    speed = traci.vehicle.getSpeed(veh_id)
                                    waiting_time = traci.vehicle.getWaitingTime(veh_id)
                                    time_loss = traci.vehicle.getTimeLoss(veh_id)
                                    
                                    if speed >= 0:  # Valid measurement
                                        speeds.append(speed)
                                        waiting_times.append(waiting_time)
                                        time_losses.append(time_loss)
                                except:
                                    continue
            
            # Get final statistics
            teleports = traci.simulation.getEndingTeleportNumber()
            
        except Exception as e:
            self.logger.error(f"Simulation failed: {e}")
            return SimulationResults(9999, 9999, 0.1, 9999, 999, 9999, 0)
        finally:
            traci.close()

        # Parse trip info for detailed metrics
        try:
            trip_results = self.parse_tripinfo_xml(trip_info_file)
            if trip_results['travel_times']:
                travel_times = trip_results['travel_times']
            if trip_results['waiting_times']:
                waiting_times = trip_results['waiting_times']
            if trip_results['speeds']:
                speeds = trip_results['speeds']
            if trip_results['time_losses']:
                time_losses = trip_results['time_losses']
        except Exception as e:
            self.logger.warning(f"Failed to parse tripinfo XML: {e}")
        
        # Fallback to reasonable penalty values if no data collected
        if not travel_times:
            travel_times = [500]
        if not waiting_times:
            waiting_times = [200]
        if not speeds:
            speeds = [5]
        if not time_losses:
            time_losses = [400]
        
        return SimulationResults(
            avg_travel_time=np.mean(travel_times),
            avg_waiting_time=np.mean(waiting_times),
            avg_speed=np.mean(speeds),
            total_time_loss=np.sum(time_losses),
            teleports=teleports,
            convergence_time=step,
            throughput=throughput_count
        )
    
    def parse_tripinfo_xml(self, filepath: Path) -> Dict[str, List[float]]:
        """Parse SUMO tripinfo XML output"""
        try:
            tree = ET.parse(filepath)
            root = tree.getroot()
            
            travel_times = []
            waiting_times = []
            speeds = []
            time_losses = []
            
            for trip in root.findall('tripinfo'):
                duration = float(trip.get('duration', 0))
                waiting_time = float(trip.get('waitingTime', 0))
                time_loss = float(trip.get('timeLoss', 0))
                route_length = float(trip.get('routeLength', 0))
                
                if duration > 0:
                    travel_times.append(duration)
                    waiting_times.append(waiting_time)
                    time_losses.append(time_loss)
                    
                    # Calculate average speed
                    if route_length > 0:
                        speeds.append(route_length / duration)
                    else:
                        speeds.append(0)
            
            return {
                'travel_times': travel_times,
                'waiting_times': waiting_times, 
                'speeds': speeds,
                'time_losses': time_losses
            }
        
        except Exception as e:
            self.logger.warning(f"XML parsing failed: {e}")
            return {'travel_times': [], 'waiting_times': [], 'speeds': [], 'time_losses': []}
    
    def objective_function(self, trial: optuna.Trial) -> float:
        """Multi-objective optimization focusing on performance metrics"""
        
        # Generate vehicle parameters for all types
        vehicle_params = {}
        for vtype in self.config.get_vehicle_types():
            vehicle_params[vtype] = self.suggest_vehicle_parameters(trial, vtype)
        
        # Run simulation
        results = self.run_simulation_with_params(vehicle_params, trial.number)
        
        # Calculate objective score using config manager
        objective_score = self.config.calculate_objective_score(
            travel_time=results.avg_travel_time,
            waiting_time=results.avg_waiting_time,
            avg_speed=results.avg_speed,
            teleports=results.teleports
        )
        
        # Log progress
        self.logger.info(f"Trial {trial.number}: Travel={results.avg_travel_time:.1f}s, "
                        f"Waiting={results.avg_waiting_time:.1f}s, Speed={results.avg_speed:.2f}m/s, "
                        f"Teleports={results.teleports}, Score={objective_score:.4f}")
        
        return objective_score
    
    def optimize(self, n_trials: int = 100, n_jobs: int = 1) -> Dict:
        """Run optimization with Optuna"""
        
        self.logger.info(f"Starting vehicle parameter optimization with {n_trials} trials")
        self.logger.info(f"Using validated_routes.rou.xml with pre-calibrated volumes")
        
        # Create study with advanced sampler
        sampler = optuna.samplers.TPESampler(
            n_startup_trials=max(20, n_trials // 5),  # Initial random trials
            n_ei_candidates=24,                        # More candidates for EI
            multivariate=True,                         # Consider parameter correlations
            group=True                                 # Group related parameters
        )
        
        study = optuna.create_study(
            direction="minimize",
            sampler=sampler,
            pruner=optuna.pruners.MedianPruner(n_warmup_steps=5, n_min_trials=5)
        )
        
        # Optimize
        study.optimize(
            self.objective_function, 
            n_trials=n_trials,
            n_jobs=n_jobs,
            show_progress_bar=True
        )
        
        self.logger.info(f"Optimization completed. Best value: {study.best_value:.4f}")
        
        # Structure results by vehicle type
        structured_params = {}
        for param, value in study.best_params.items():
            vtype, param_name = param.split('_', 1)
            if vtype not in structured_params:
                structured_params[vtype] = {}
            structured_params[vtype][param_name] = value
        
        # Store best parameters
        self.best_params = structured_params
        self.best_score = study.best_value
        
        return {
            'best_params': structured_params,
            'best_value': study.best_value,
            'study': study,
            'n_trials': len(study.trials),
            'optimization_history': [trial.value for trial in study.trials if trial.value is not None]
        }

if __name__ == "__main__":
    # Example usage
    config = ConfigManager()
    optimizer = VehicleOptimizer(config)
    
    print("Starting vehicle parameter optimization...")
    print("Using validated_routes.rou.xml with pre-calibrated volumes")
    
    results = optimizer.optimize(n_trials=5)
    
    print("\nOptimization Results:")
    print(f"Best objective value: {results['best_value']:.4f}")
    print(f"Total trials completed: {results['n_trials']}")
    
    print("\nOptimal parameters by vehicle type:")
    for vtype, params in results['best_params'].items():
        print(f"\n{vtype}:")
        for param, value in params.items():
            print(f"  {param}: {value:.4f}")
    
    # Show improvement over baseline
    improvement = (1.0 - results['best_value']) * 100
    print(f"\nEstimated performance improvement: {improvement:.1f}%")