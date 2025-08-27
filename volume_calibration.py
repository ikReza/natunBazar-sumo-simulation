#!/usr/bin/env python3
import traci
import json
import os

class VolumeCalibrator:
    def __init__(self, config_file="sumo_files/simulation.sumocfg", output_file="calibration_results.txt"):
        self.config_file = config_file
        # Create directory if it doesn't exist
        self.output_dir = "calibration_validation"
        os.makedirs(self.output_dir, exist_ok=True)
        
        # Set full path for output file
        self.output_file = os.path.join(self.output_dir, output_file)
        
        # Observed traffic volumes (vehicles per hour)
        self.observed_volumes = {
            "south_to_north": 1890,
            "north_to_south": 2070,
            "west_to_north": 650,
            "east_to_south": 1050,
            "north_to_east": 1200,
            "south_to_west": 650,
            "east_to_east": 250
        }
        
        # Initial calibration factors (multiplier for vehsPerHour)
        self.calibration_factors = {route: 1.0 for route in self.observed_volumes.keys()}
        
        # Mapping SUMO route IDs to friendly names
        self.route_mapping = {
            "route_south_to_north": "south_to_north",
            "route_north_to_south": "north_to_south",
            "route_west_to_north": "west_to_north",
            "route_east_to_south": "east_to_south",
            "route_north_to_east": "north_to_east",
            "route_south_to_west": "south_to_west",
            "route_east_to_east": "east_to_east"
        }

    def run_simulation(self):
        """Run SUMO simulation and count vehicles per route"""
        simulated_volumes = {name: 0 for name in self.route_mapping.values()}
        seen_vehicles = set()

        traci.start(["sumo", "-c", self.config_file, "--no-step-log", "--no-warnings"])
        
        while traci.simulation.getMinExpectedNumber() > 0:
            traci.simulationStep()
            for veh_id in traci.vehicle.getIDList():
                if veh_id not in seen_vehicles:
                    seen_vehicles.add(veh_id)
                    route_id = traci.vehicle.getRouteID(veh_id)
                    if route_id in self.route_mapping:
                        simulated_volumes[self.route_mapping[route_id]] += 1

        traci.close()
        return simulated_volumes
    
    def save_calibration_factors(self):
        """Save calibration factors to a JSON file"""
        file_path = os.path.join(self.output_dir, "calibration_factors.json")
        with open(file_path, "w") as f:
            json.dump(self.calibration_factors, f, indent=4)
        print(f"Calibration factors saved to {file_path}")

    def calibrate(self, max_iterations=5, tolerance=0.15):
        """Iteratively adjust flow volumes until simulated matches observed"""
        with open(self.output_file, "w", encoding="utf-8") as f:
            for iteration in range(max_iterations):
                f.write(f"\nCalibration Iteration {iteration + 1}\n")
                print(f"\nCalibration Iteration {iteration + 1}")
                simulated = self.run_simulation()
                
                total_error = 0
                for route, observed in self.observed_volumes.items():
                    sim_value = simulated.get(route, 0)
                    error = abs(sim_value - observed) / observed
                    total_error += error
                    
                    line = f"{route}: observed={observed}, simulated={sim_value}, error={error*100:.1f}%\n"
                    print(line.strip())
                    f.write(line)
                    
                    # Adjust calibration factor
                    if sim_value > 0:
                        factor = observed / sim_value
                        self.calibration_factors[route] *= (0.5 * factor + 0.5)

                avg_error = total_error / len(self.observed_volumes)
                summary = f"Average error: {avg_error*100:.1f}%\n"
                print(summary.strip())
                f.write(summary)
                
                if avg_error < tolerance:
                    msg = "Calibration converged ✓\n"
                    print(msg.strip())
                    f.write(msg)
                    break

            f.write("\nFinal calibration factors:\n")
            print("\nFinal calibration factors:")
            for route, factor in self.calibration_factors.items():
                line = f"{route}: {factor:.3f}\n"
                print(line.strip())
                f.write(line)

        # Save calibration factors to JSON file
        self.save_calibration_factors()

        return self.calibration_factors

if __name__ == "__main__":
    calibrator = VolumeCalibrator()
    best_factors = calibrator.calibrate(max_iterations=5, tolerance=0.15)