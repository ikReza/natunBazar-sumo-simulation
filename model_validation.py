import traci
import math
import json
import os
import xml.etree.ElementTree as ET
import shutil

class ModelValidator:
    def __init__(self, config_file="sumo_files/simulation.sumocfg", output_file="validation_results.txt"):
        self.config_file = config_file
        self.output_dir = "calibration_validation"
        os.makedirs(self.output_dir, exist_ok=True)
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
        
        # Load calibration factors (from previous calibration)
        json_file = os.path.join(self.output_dir, "calibration_factors.json")
        try:
            with open(json_file, "r") as f:
                self.calibration_factors = json.load(f)
            print(f"Loaded calibration factors from {json_file}")
            print("Calibration factors:")
            for route, factor in self.calibration_factors.items():
                print(f"  {route}: {factor:.3f}")
        except FileNotFoundError:
            print(f"Warning: No calibration factors found at {json_file}. Using default values.")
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
        
        # Create adjusted route file with calibration factors applied
        self.create_adjusted_route_file()
    
    def create_adjusted_route_file(self):
        """Create a new route file with calibration factors applied"""
        # Path to original route file
        original_route_file = "sumo_files/original_routes.rou.xml"
        adjusted_route_file = "sumo_files/routes_calibrated.rou.xml"
        
        # Parse the original route file
        tree = ET.parse(original_route_file)
        root = tree.getroot()
        
        print("\nApplying calibration factors to route file:")
        print(f"Original route file: {original_route_file}")
        print(f"Adjusted route file: {adjusted_route_file}")
        
        # Find all flow elements and adjust their vehsPerHour
        flows_updated = 0
        for flow in root.findall('flow'):
            flow_id = flow.get('id')
            route_id = flow.get('route')
            print(f"\nProcessing flow: {flow_id} using route: {route_id}")
            
            # Map route ID to our friendly names
            if route_id in self.route_mapping:
                route_name = self.route_mapping[route_id]
                print(f"  Mapped to route: {route_name}")
                
                if route_name in self.calibration_factors:
                    # Get original vehsPerHour
                    original_vehs = float(flow.get('vehsPerHour'))
                    factor = self.calibration_factors[route_name]
                    
                    # Apply calibration factor
                    adjusted_vehs = original_vehs * factor
                    flow.set('vehsPerHour', str(math.ceil(adjusted_vehs)))
                    flows_updated += 1
                    
                    print(f"  Original volume: {original_vehs}")
                    print(f"  Calibration factor: {factor:.3f}")
                    print(f"  Adjusted volume: {adjusted_vehs:.1f}")
                else:
                    print(f"  Warning: No calibration factor found for {route_name}")
            else:
                print(f"  Warning: Route ID {route_id} not in route mapping")
                print(f"  Available route mappings: {list(self.route_mapping.keys())}")
        
        print(f"\nTotal flows updated: {flows_updated}")
        
        # Save the adjusted route file
        tree.write(adjusted_route_file)
        print(f"Created adjusted route file at {adjusted_route_file}")
        
        # Verify the adjusted route file was created
        if os.path.exists(adjusted_route_file):
            print("Adjusted route file successfully created")
        else:
            print("ERROR: Adjusted route file was not created")
        
        # Create temporary config file that uses the adjusted route file
        self.create_temp_config_file(adjusted_route_file)
    
    def create_temp_config_file(self, adjusted_route_file):
        """Create a temporary config file that uses the adjusted route file"""
        # Path for temporary config file
        temp_config_file = "sumo_files/temp_simulation.sumocfg"
        
        # Copy the original config file to the temporary location
        shutil.copy2(self.config_file, temp_config_file)
        print(f"Copied original config file to {temp_config_file}")
        
        # Parse the temporary config file
        tree = ET.parse(temp_config_file)
        root = tree.getroot()
        
        # Find the input element
        input_element = root.find('input')
        if input_element is not None:
            # Get just the filename of the adjusted route file (without directory)
            adjusted_route_filename = os.path.basename(adjusted_route_file)
            print(f"Setting route-files to: {adjusted_route_filename}")
            
            # Find the route-files element within the input element
            route_files_element = input_element.find('route-files')
            if route_files_element is not None:
                # Update the value attribute of the route-files element
                route_files_element.set('value', adjusted_route_filename)
                print(f"Updated route-files element to use {adjusted_route_filename}")
            else:
                print("ERROR: Could not find route-files element in config file")
        else:
            print("ERROR: Could not find input element in config file")
        
        # Save the updated temporary config file
        tree.write(temp_config_file)
        
        # Verify the temp config file was updated
        with open(temp_config_file, 'r') as f:
            content = f.read()
            if adjusted_route_filename in content:
                print("Temp config file successfully updated")
            else:
                print("ERROR: Temp config file was not updated correctly")
        
        # Update the config file path for simulation
        self.config_file = temp_config_file
    
    def run_simulation(self):
        """Run SUMO simulation with adjusted parameters and count vehicles per route"""
        simulated_volumes = {name: 0 for name in self.route_mapping.values()}
        seen_vehicles = set()
        
        # Start SUMO with the temporary config file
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
    
    def calculate_validation_metrics(self, simulated_volumes):
        """Calculate APE and GEH statistics for validation"""
        validation_results = {}
        total_ape = 0
        geh_under_5 = 0
        geh_under_10 = 0
        
        for route, observed in self.observed_volumes.items():
            simulated = simulated_volumes.get(route, 0)
            
            # Calculate APE (Absolute Percentage Error)
            ape = abs(observed - simulated) / observed * 100
            total_ape += ape
            
            # Calculate GEH statistic
            if observed + simulated > 0:
                geh = math.sqrt((observed - simulated)**2 / ((observed + simulated)/2))
            else:
                geh = float('inf')  # Handle division by zero
            
            # Count GEH categories
            if geh < 5:
                geh_under_5 += 1
            if geh < 10:
                geh_under_10 += 1
                
            validation_results[route] = {
                'APE': ape,
                'GEH': geh,
                'observed': observed,
                'simulated': simulated
            }
        
        # Calculate aggregate metrics
        avg_ape = total_ape / len(self.observed_volumes)
        percent_geh_under_5 = (geh_under_5 / len(self.observed_volumes)) * 100
        percent_geh_under_10 = (geh_under_10 / len(self.observed_volumes)) * 100
        
        return validation_results, {
            'avg_APE': avg_ape,
            'percent_GEH_under_5': percent_geh_under_5,
            'percent_GEH_under_10': percent_geh_under_10,
            'total_routes': len(self.observed_volumes)
        }
    
    def validate(self):
        """Run validation with calibrated parameters"""
        # Run simulation with calibrated parameters
        simulated = self.run_simulation()
        
        # Calculate validation metrics
        validation_results, aggregate_metrics = self.calculate_validation_metrics(simulated)
        
        # Write results to file and console
        with open(self.output_file, "w", encoding="utf-8") as f:
            f.write("=== MODEL VALIDATION RESULTS ===\n")
            print("=== MODEL VALIDATION RESULTS ===")
            
            # Write individual route metrics
            f.write("\nPer-Route Metrics:\n")
            print("\nPer-Route Metrics:")
            
            for route, metrics in validation_results.items():
                line = (f"{route}: APE={metrics['APE']:.1f}%, GEH={metrics['GEH']:.2f}, "
                        f"Observed={metrics['observed']}, Simulated={metrics['simulated']}\n")
                print(line.strip())
                f.write(line)
            
            # Write aggregate metrics
            f.write("\nAggregate Metrics:\n")
            print("\nAggregate Metrics:")
            
            agg_lines = [
                f"Average APE: {aggregate_metrics['avg_APE']:.1f}%\n",
                f"Routes with GEH < 5: {aggregate_metrics['percent_GEH_under_5']:.1f}%\n",
                f"Routes with GEH < 10: {aggregate_metrics['percent_GEH_under_10']:.1f}%\n"
            ]
            
            for line in agg_lines:
                print(line.strip())
                f.write(line)
            
            # Validation assessment
            f.write("\nValidation Assessment:\n")
            print("\nValidation Assessment:")
            
            if aggregate_metrics['avg_APE'] < 10 and aggregate_metrics['percent_GEH_under_10'] >= 85:
                assessment = "Model validation PASSED ✓\n"
            else:
                assessment = "Model validation FAILED ✗\n"
                
            print(assessment.strip())
            f.write(assessment)
        
        # Clean up temporary files
        self.cleanup_temp_files()
        
        return validation_results, aggregate_metrics
    
    def cleanup_temp_files(self):
        """Clean up temporary files created during validation"""
        temp_files = [
            "sumo_files/temp_simulation.sumocfg",
            "sumo_files/routes_calibrated.rou.xml"
        ]
        
        print("\nCleaning up temporary files...")
        for file_path in temp_files:
            if os.path.exists(file_path):
                os.remove(file_path)
                print(f"Removed {file_path}")
            else:
                print(f"File not found: {file_path}")

if __name__ == "__main__":
    validator = ModelValidator()
    validation_results, aggregate_metrics = validator.validate()