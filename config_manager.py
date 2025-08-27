#!/usr/bin/env python3
"""
Configuration Manager for SUMO Traffic Optimization
Uses pre-validated traffic volumes from validated_routes.rou.xml
"""

import json
import pandas as pd
from dataclasses import dataclass
from typing import Dict, List

@dataclass
class OptimizationTargets:
    """Store optimization targets for performance metrics"""
    avg_travel_time: float = 450.0  # Target travel time (seconds)
    avg_waiting_time: float = 90.0   # Target waiting time (seconds)
    avg_speed: float = 8.5          # Target average speed (m/s)
    max_teleports: int = 5          # Maximum teleports allowed
    
class ConfigManager:
    def __init__(self):
        # Key vehicle parameters for Bangladesh traffic optimization
        # Bounds based on realistic ranges for aggressive urban traffic
        self.vehicle_param_bounds = {
            "rickshawDist": {
                "accel": (0.8, 1.5),      # Moderate acceleration
                "decel": (2.5, 4.5),      # Quick braking capability
                "sigma": (0.7, 1.0),      # High randomness/aggressiveness
                "speedFactor": (1.1, 1.4), # Speed above limit
                "tau": (0.4, 0.8),        # Small headway
                "lcSpeedGain": (1.0, 1.5), # Lane change aggressiveness
                "lcPushy": (0.6, 0.9),    # Push for lane changes
                "minGap": (0.1, 0.3)      # Small gaps accepted
            },
            "motorcycleDist": {
                "accel": (2.0, 3.5),      # High acceleration
                "decel": (5.0, 8.0),      # Strong braking
                "sigma": (0.5, 0.8),      # Moderate randomness
                "speedFactor": (1.2, 1.6), # High speed factor
                "tau": (0.3, 0.7),        # Very small headway
                "lcSpeedGain": (1.2, 2.0), # Very aggressive lane changing
                "lcPushy": (0.8, 1.0),    # Maximum pushiness
                "minGap": (0.1, 0.3)      # Minimal gaps
            },
            "cngDist": {
                "accel": (1.4, 2.2),      # Moderate acceleration
                "decel": (3.5, 5.5),      # Good braking
                "sigma": (0.5, 0.8),      # Moderate randomness
                "speedFactor": (1.1, 1.4), # Moderate speeding
                "tau": (0.5, 0.9),        # Small headway
                "lcSpeedGain": (0.8, 1.2), # Moderate lane changing
                "lcPushy": (0.5, 0.8),    # Moderate pushiness
                "minGap": (0.2, 0.5)      # Small gaps
            },
            "carDist": {
                "accel": (2.0, 3.2),      # Good acceleration
                "decel": (4.0, 6.0),      # Strong braking
                "sigma": (0.3, 0.6),      # Lower randomness
                "speedFactor": (1.0, 1.3), # Moderate speeding
                "tau": (0.6, 1.0),        # Larger headway
                "lcSpeedGain": (0.6, 1.0), # Conservative lane changing
                "lcPushy": (0.4, 0.7),    # Moderate pushiness
                "minGap": (0.5, 1.0)      # Larger gaps
            },
            "busDist": {
                "accel": (0.8, 1.5),      # Lower acceleration
                "decel": (2.5, 4.0),      # Moderate braking
                "sigma": (0.3, 0.6),      # Low randomness
                "speedFactor": (1.0, 1.2), # Minimal speeding
                "tau": (0.8, 1.2),        # Large headway
                "lcSpeedGain": (1.0, 1.4), # Strategic lane changing
                "lcPushy": (0.6, 0.9),    # Moderate pushiness
                "minGap": (0.8, 1.5)      # Large gaps
            }
        }
        
        # Traffic light optimization bounds (phase durations in seconds)
        self.tl_param_bounds = {
            "ns_green": (45, 70),      # North-South green phase (main arterial)
            "ns_yellow": (2, 5),       # North-South yellow
            "ew_green": (20, 40),      # East-West green phase  
            "ew_yellow": (2, 5),       # East-West yellow
            "cycle_length": (75, 120)  # Total cycle constraint
        }
        
        # Optimization targets (what we want to achieve)
        self.optimization_targets = OptimizationTargets()
        
        # Weights for multi-objective optimization
        self.optimization_weights = {
            "travel_time_weight": 0.4,      # Primary objective
            "waiting_time_weight": 0.3,     # Secondary objective
            "speed_weight": 0.2,            # Maintain reasonable speeds
            "stability_weight": 0.1         # Simulation stability (teleports)
        }
    
    def get_vehicle_types(self) -> List[str]:
        """Get list of vehicle types to optimize"""
        return ["rickshawDist", "motorcycleDist", "cngDist", "carDist", "busDist"]
    
    def get_optimization_objectives(self) -> Dict[str, str]:
        """Define optimization objectives"""
        return {
            "primary": "minimize_travel_time",
            "secondary": "minimize_waiting_time", 
            "tertiary": "maximize_average_speed",
            "constraint": "maintain_simulation_stability"
        }
    
    def calculate_objective_score(self, travel_time: float, waiting_time: float, 
                                 avg_speed: float, teleports: int) -> float:
        """Calculate multi-objective score"""
        
        # Normalize metrics against targets
        travel_score = travel_time / self.optimization_targets.avg_travel_time
        waiting_score = waiting_time / self.optimization_targets.avg_waiting_time
        speed_penalty = max(0, (self.optimization_targets.avg_speed - avg_speed) / self.optimization_targets.avg_speed)
        
        # Penalty for teleports (simulation instability)
        teleport_penalty = 1.0 if teleports <= self.optimization_targets.max_teleports else 1.5
        
        # Weighted combination
        objective_score = (
            self.optimization_weights["travel_time_weight"] * travel_score +
            self.optimization_weights["waiting_time_weight"] * waiting_score +
            self.optimization_weights["speed_weight"] * speed_penalty +
            self.optimization_weights["stability_weight"] * (teleports / 10)
        ) * teleport_penalty
        
        return objective_score
    
    def save_config(self, filepath: str):
        """Save configuration to JSON"""
        config = {
            "vehicle_param_bounds": self.vehicle_param_bounds,
            "tl_param_bounds": self.tl_param_bounds,
            "optimization_targets": {
                "avg_travel_time": self.optimization_targets.avg_travel_time,
                "avg_waiting_time": self.optimization_targets.avg_waiting_time,
                "avg_speed": self.optimization_targets.avg_speed,
                "max_teleports": self.optimization_targets.max_teleports
            },
            "optimization_weights": self.optimization_weights
        }
        
        with open(filepath, 'w') as f:
            json.dump(config, f, indent=2)
    
    def load_config(self, filepath: str):
        """Load configuration from JSON"""
        with open(filepath, 'r') as f:
            config = json.load(f)
        
        # Update instance variables
        self.vehicle_param_bounds = config["vehicle_param_bounds"]
        self.tl_param_bounds = config["tl_param_bounds"]
        
        targets = config["optimization_targets"]
        self.optimization_targets = OptimizationTargets(
            avg_travel_time=targets["avg_travel_time"],
            avg_waiting_time=targets["avg_waiting_time"],
            avg_speed=targets["avg_speed"],
            max_teleports=targets["max_teleports"]
        )
        
        self.optimization_weights = config["optimization_weights"]

if __name__ == "__main__":
    # Example usage
    config = ConfigManager()
    config.save_config("optimization_config.json")
    print("Configuration saved successfully!")
    
    print("\nOptimization Configuration Summary:")
    print(f"Vehicle types to optimize: {config.get_vehicle_types()}")
    print(f"Optimization objectives: {config.get_optimization_objectives()}")
    print(f"Target travel time: {config.optimization_targets.avg_travel_time}s")
    print(f"Target waiting time: {config.optimization_targets.avg_waiting_time}s")
    print(f"Target average speed: {config.optimization_targets.avg_speed} m/s")