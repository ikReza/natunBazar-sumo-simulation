"""
Traffic Light Timing Optimizer for Bangladesh Traffic Intersection
Uses validated_routes.rou.xml and focuses on timing optimization
"""

import optuna
import numpy as np
import traci
import xml.etree.ElementTree as ET
from typing import Dict
import logging
import tempfile
import os
import json
import datetime
from config_manager import ConfigManager

class TrafficLightOptimizer:
    def __init__(self, config_manager: ConfigManager, sumo_config: str = "sumo_files/tl_simulation.sumocfg"):
        self.config = config_manager
        self.sumo_config = sumo_config
        self.simulation_time = 3600
        self.warmup_time = 300
        
        # Setup logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Best parameters tracking
        self.best_params_file = "optimization/tl_best_params.json"
        self.best_score = float('inf')
        
        self.logger.info("Traffic light optimizer initialized with validated volumes")
        
    def save_best_params(self, params: Dict, score: float, trial_number: int):
        """Save best parameters if current score is better"""
        if score < self.best_score:
            self.best_score = score
            
            # Create directory if it doesn't exist
            os.makedirs(os.path.dirname(self.best_params_file), exist_ok=True)
            
            data = {
                'best_params': params,
                'best_score': score,
                'trial_number': trial_number,
                'timestamp': datetime.datetime.now().isoformat(),
                'cycle_length': params.get('cycle_length', 0)
            }
            
            try:
                with open(self.best_params_file, 'w') as f:
                    json.dump(data, f, indent=2)
                    
                self.logger.info(f"NEW BEST! Trial {trial_number}: Score={score:.4f} - Saved to {self.best_params_file}")
            except Exception as e:
                self.logger.error(f"Failed to save best params: {e}")
        
    def generate_traffic_light_xml(self, phase_durations: Dict[str, int], output_path: str):
        """Generate traffic light XML with optimized phase durations"""
        
        root = ET.Element("additional")
        root.set("xmlns:xsi", "http://www.w3.org/2001/XMLSchema-instance")
        root.set("xsi:noNamespaceSchemaLocation", "http://sumo.dlr.de/xsd/additional_file.xsd")
        
        # Traffic light logic - use a different programID to avoid conflicts
        tl_logic = ET.SubElement(root, "tlLogic")
        tl_logic.set("id", "0")
        tl_logic.set("type", "static")
        tl_logic.set("programID", "optimized")
        tl_logic.set("offset", "0")
        
        # Phase 1: North-South green
        phase1 = ET.SubElement(tl_logic, "phase")
        phase1.set("duration", str(phase_durations["ns_green"]))
        phase1.set("state", "GGgGGGrrGGgGGGrr")
        
        # Phase 2: North-South yellow
        phase2 = ET.SubElement(tl_logic, "phase")
        phase2.set("duration", str(phase_durations["ns_yellow"]))
        phase2.set("state", "GygyyyrrGygyyyrr")
        
        # Phase 3: East-West green
        phase3 = ET.SubElement(tl_logic, "phase")
        phase3.set("duration", str(phase_durations["ew_green"]))
        phase3.set("state", "GrGrrrGGGrGrrrGG")
        
        # Phase 4: East-West yellow
        phase4 = ET.SubElement(tl_logic, "phase")
        phase4.set("duration", str(phase_durations["ew_yellow"]))
        phase4.set("state", "GrgrrryyGrgrrryy")
        
        # Write to file
        tree = ET.ElementTree(root)
        ET.indent(tree, space="  ", level=0)
        tree.write(output_path, encoding='utf-8', xml_declaration=True)
    
    def suggest_tl_parameters(self, trial: optuna.Trial) -> Dict[str, int]:
        """Suggest traffic light phase durations"""
        bounds = self.config.tl_param_bounds
        
        ns_green = trial.suggest_int("ns_green", *bounds["ns_green"])
        ns_yellow = trial.suggest_int("ns_yellow", *bounds["ns_yellow"]) 
        ew_green = trial.suggest_int("ew_green", *bounds["ew_green"])
        ew_yellow = trial.suggest_int("ew_yellow", *bounds["ew_yellow"])
        
        # Ensure cycle length constraint
        cycle_length = ns_green + ns_yellow + ew_green + ew_yellow
        min_cycle, max_cycle = bounds["cycle_length"]
        
        if cycle_length < min_cycle:
            scale = min_cycle / cycle_length
            ns_green = int(ns_green * scale)
            ew_green = int(ew_green * scale)
        elif cycle_length > max_cycle:
            scale = max_cycle / cycle_length
            ns_green = int(ns_green * scale)
            ew_green = int(ew_green * scale)
        
        final_cycle = ns_green + ns_yellow + ew_green + ew_yellow
        
        return {
            "ns_green": ns_green,
            "ns_yellow": ns_yellow,
            "ew_green": ew_green,
            "ew_yellow": ew_yellow,
            "cycle_length": final_cycle
        }
    
    def evaluate_tl_performance(self, phase_durations: Dict[str, int], trial_number: int = 0) -> Dict[str, float]:
        """Evaluate traffic light performance with given phase durations"""
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.xml', delete=False) as tf:
            temp_tl_file = tf.name
            
        try:
            self.generate_traffic_light_xml(phase_durations, temp_tl_file)
            
            sumo_cmd = [
                "sumo", "-c", self.sumo_config,
                "--seed", str(trial_number),
                "--no-step-log", "--no-warnings",
                "--additional-files", f"sumo_files/busBay.add.xml,{temp_tl_file}",
                "--route-files", "sumo_files/routes_calibrated.rou.xml",
                "--tripinfo-output", f"tl_tripinfo_{trial_number}.xml",
                "--summary-output", f"tl_summary_{trial_number}.xml",
                "--time-to-teleport", "300"
            ]
            
            # Initialize metrics
            queue_lengths = []
            throughput_count = 0
            speeds = []
            
            traci.start(sumo_cmd)
            
            step = 0
            while step < self.simulation_time and traci.simulation.getMinExpectedNumber() > 0:
                traci.simulationStep()
                step += 1
                
                if step > self.warmup_time and step % 30 == 0:
                    # Sample queue lengths
                    junction_lanes = ["south_to_0_0", "south_to_0_1", "north_to_0_0", "north_to_0_1", 
                                     "west_to_0_0", "east_to_u_turn_0"]
                    
                    current_queue = 0
                    for lane in junction_lanes:
                        try:
                            waiting_vehicles = traci.lane.getLastStepHaltingNumber(lane)
                            current_queue += waiting_vehicles
                        except:
                            pass
                    
                    queue_lengths.append(current_queue)
                    
                    # Sample vehicle data
                    current_vehicles = traci.vehicle.getIDList()
                    throughput_count += len(current_vehicles)
                    
                    for veh_id in current_vehicles:
                        try:
                            speed = traci.vehicle.getSpeed(veh_id)
                            if speed >= 0:
                                speeds.append(speed)
                        except:
                            continue
            
            traci.close()
            
            # Calculate metrics
            avg_queue_length = np.mean(queue_lengths) if queue_lengths else 0
            max_queue_length = max(queue_lengths) if queue_lengths else 0
            avg_speed = np.mean(speeds) if speeds else 5.0
            
            # Parse trip info
            try:
                tree = ET.parse(f"tl_tripinfo_{trial_number}.xml")
                root = tree.getroot()
                
                waiting_times = []
                travel_times = []
                
                for trip in root.findall('tripinfo'):
                    waiting_times.append(float(trip.get('waitingTime', 0)))
                    travel_times.append(float(trip.get('duration', 0)))
                
                total_waiting_time = np.sum(waiting_times) if waiting_times else 9999
                avg_travel_time = np.mean(travel_times) if travel_times else 999
                
            except Exception as e:
                self.logger.warning(f"Failed to parse tripinfo: {e}")
                total_waiting_time = 9999
                avg_travel_time = 999
            
            return {
                "avg_travel_time": avg_travel_time,
                "total_waiting_time": total_waiting_time,
                "avg_queue_length": avg_queue_length,
                "max_queue_length": max_queue_length,
                "throughput": throughput_count,
                "avg_speed": avg_speed,
                "cycle_length": phase_durations["cycle_length"]
            }
            
        except Exception as e:
            self.logger.error(f"TL evaluation failed: {e}")
            return {
                "avg_travel_time": 999,
                "total_waiting_time": 9999,
                "avg_queue_length": 50,
                "max_queue_length": 100,
                "throughput": 1,
                "avg_speed": 2.0,
                "cycle_length": 120
            }
        finally:
            # Cleanup
            if 'traci' in locals():
                traci.close()
            if os.path.exists(temp_tl_file):
                os.unlink(temp_tl_file)
            for temp_file in [f"tl_tripinfo_{trial_number}.xml", f"tl_summary_{trial_number}.xml"]:
                if os.path.exists(temp_file):
                    try:
                        os.unlink(temp_file)
                    except:
                        pass
    
    def tl_objective_function(self, trial: optuna.Trial) -> float:
        """Objective function for traffic light optimization"""
        
        # Get phase durations
        phase_durations = self.suggest_tl_parameters(trial)
        
        # Evaluate performance
        performance = self.evaluate_tl_performance(phase_durations, trial.number)
        
        # Calculate objective score
        objective_score = self.config.calculate_objective_score(
            travel_time=performance["avg_travel_time"],
            waiting_time=performance["total_waiting_time"] / 10,
            avg_speed=performance["avg_speed"],
            teleports=0
        )
        
        # Additional penalties
        queue_penalty = min(1.5, performance["max_queue_length"] / 25)
        cycle_efficiency = performance["cycle_length"] / 90
        
        final_score = objective_score * (1 + 0.2 * queue_penalty + 0.1 * abs(1 - cycle_efficiency))
        
        # Save if this is the best so far
        self.save_best_params(phase_durations, final_score, trial.number)
        
        # Log progress
        self.logger.info(f"Trial {trial.number}: Travel={performance['avg_travel_time']:.1f}s, "
                        f"Waiting={performance['total_waiting_time']:.1f}s, "
                        f"Queue={performance['max_queue_length']:.1f}, "
                        f"Cycle={phase_durations['cycle_length']}s, Score={final_score:.4f}")
        
        return final_score
    
    def optimize_traffic_lights(self, n_trials: int = 30) -> Dict:
        """Optimize traffic light timing"""
        
        self.logger.info(f"Starting traffic light optimization with {n_trials} trials")
        self.logger.info("Using routes_calibrated.rou.xml with pre-calibrated volumes")
        
        # Create study with fixed parameters
        sampler = optuna.samplers.TPESampler(
            n_startup_trials=10,  # Fixed startup trials
            multivariate=True,    # Consider parameter correlations
            n_ei_candidates=24    # Increase exploration
        )
        study = optuna.create_study(
            direction="minimize", 
            sampler=sampler,
            pruner=None  # Remove pruner to ensure all trials run
        )
        
        # Optimize - best params are automatically saved during trials
        study.optimize(self.tl_objective_function, n_trials=n_trials, show_progress_bar=True)
        
        best_params = self.suggest_tl_parameters(study.best_trial)
        
        self.logger.info(f"Optimization completed. Best value: {study.best_value:.4f}")
        self.logger.info(f"Optimal phase durations: {best_params}")
        
        # Generate final optimized traffic light file
        self.generate_traffic_light_xml(best_params, "traffic_lights_optimized.add.xml")
        self.logger.info("Optimized traffic light file saved as: traffic_lights_optimized.add.xml")
        
        return {
            'best_params': best_params,
            'best_value': study.best_value,
            'study': study,
            'n_trials': len(study.trials),
            'optimization_history': [trial.value for trial in study.trials if trial.value is not None]
        }

    def load_previous_best(self) -> Dict:
        """Load previously saved best parameters"""
        try:
            if os.path.exists(self.best_params_file):
                with open(self.best_params_file, 'r') as f:
                    data = json.load(f)
                    self.logger.info(f"Loaded previous best from trial {data.get('trial_number', 'Unknown')}: "
                                   f"Score={data.get('best_score', 'Unknown'):.4f}")
                    return data
            else:
                self.logger.info("No previous best parameters found")
                return {}
        except Exception as e:
            self.logger.error(f"Failed to load previous best: {e}")
            return {}

if __name__ == "__main__":
    config = ConfigManager()
    tl_optimizer = TrafficLightOptimizer(config)
    
    print("Traffic Light Optimization")
    print("=" * 50)
    
    # Check for previous best
    prev_best = tl_optimizer.load_previous_best()
    if prev_best:
        print(f"Previous best from trial {prev_best.get('trial_number', 'Unknown')}")
        print(f"Score: {prev_best.get('best_score', 'Unknown'):.4f}")
        print(f"Saved at: {prev_best.get('timestamp', 'Unknown')}")
        print("-" * 50)
    
    results = tl_optimizer.optimize_traffic_lights(n_trials=30)
    
    print(f"\nFINAL RESULTS:")
    print(f"Best objective value: {results['best_value']:.4f}")
    print(f"Total trials completed: {results['n_trials']}")
    
    print(f"\nOptimal phase durations:")
    for phase, duration in results['best_params'].items():
        print(f"  {phase}: {duration}s")
    
    # Calculate green time ratios
    ns_green = results['best_params']['ns_green']
    ew_green = results['best_params']['ew_green']
    cycle_length = results['best_params']['cycle_length']
    
    print(f"\nGreen time allocation:")
    print(f"  North-South: {ns_green/cycle_length:.1%} of cycle")
    print(f"  East-West: {ew_green/cycle_length:.1%} of cycle")
    
    print(f"\nFiles generated:")
    print(f"  - traffic_lights_optimized.add.xml")
    print(f"  - {tl_optimizer.best_params_file}")