# Bangladesh Traffic Optimization Framework

A comprehensive optimization framework for SUMO traffic simulation parameters, specifically calibrated for Bangladesh traffic conditions using real-world validation data.

## Overview

This framework optimizes both vehicle behavior parameters and traffic light timing to improve traffic flow while maintaining volume accuracy against observed data. The optimization uses your validated simulation (3.4% average error) as a baseline.

## File Structure

```
├── config_manager.py              # Configuration and validation data management
├── vehicle_optimizer.py           # Vehicle parameter optimization using Optuna
├── traffic_light_optimizer.py     # Traffic light timing optimization
├── optimization_coordinator.py    # Main optimization coordinator
├── results_analyzer.py           # Post-processing and analysis utilities
├── requirements.txt              # Python dependencies
├── routes_optimized.rou.xml      # Updated routes file with validation data
├── traffic_lights.add.xml        # Base traffic light configuration
├── simulation_optimized.sumocfg  # Enhanced simulation configuration
└── README.md                     # This file
```

## Installation

1. **Install SUMO**: Ensure SUMO is installed and `sumo` and `traci` are available in your PATH.

2. **Install Python dependencies**:

```bash
pip install -r requirements.txt
```

3. **Verify your SUMO files**: Ensure you have:
   - `network.net.xml` (your network file)
   - `busBay.add.xml` (bus stop definitions)

## Quick Start

### 1. Run Combined Optimization (Recommended)

```bash
python optimization_coordinator.py --mode combined --vehicle-trials 100 --tl-trials 50 --iterations 3
```

This runs alternating optimization of vehicle parameters and traffic lights.

### 2. Run Individual Optimizations

**Vehicle parameters only**:

```bash
python optimization_coordinator.py --mode vehicle --vehicle-trials 150
```

**Traffic lights only**:

```bash
python optimization_coordinator.py --mode traffic-light --tl-trials 50
```

### 3. Validate Results

```bash
python optimization_coordinator.py --mode validate
```

## Understanding Your Validation Data Integration

Your validation results have been integrated into the framework:

### Volume Accuracy (from validation_output.txt)

- **Baseline Error**: 3.4% average
- **Target**: <5% for optimized solution
- **Best Performing**: east_to_south (0.0% error)
- **Needs Improvement**: north_to_east (13.1% error)

### Performance Targets (from validation_output.txt)

- **Average Travel Time**: 486.25s
- **Average Waiting Time**: 112.52s
- **Average Speed**: 7.19 m/s
- **Time Loss**: 332.37s

### Calibration Factors Applied

```python
south_to_north: 0.963
north_to_south: 0.987
west_to_north: 0.999
east_to_south: 1.000
north_to_east: 1.075  # Highest adjustment needed
south_to_west: 0.999
east_to_east: 1.000
```

## Optimization Parameters

### Vehicle Parameters Being Optimized

**High Priority (Bangladesh-specific)**:

- `accel` - Acceleration behavior
- `decel` - Deceleration/braking
- `sigma` - Driving randomness (aggressiveness)
- `speedFactor` - Speed relative to limit
- `lcPushy` - Lane change aggressiveness
- `tau` - Headway time

**Medium Priority**:

- `lcSpeedGain` - Lane change speed motivation
- `minGap` - Minimum gap maintenance

### Traffic Light Parameters

- **NS Green**: 45-70s (main arterial - Progati Sarani)
- **EW Green**: 20-40s (secondary - Madani Avenue)
- **Yellow Times**: 2-5s each
- **Cycle Length**: 75-120s total

## Vehicle Type Priorities

Based on your traffic composition:

1. **High Priority**: `motorcycleDist` (34%), `carDist` (19%), `cngDist` (14%)
2. **Medium Priority**: `rickshawDist` (12%), `busDist` (10%), `microbusDist` (8%)
3. **Low Priority**: `truckDist` (1%), `bicycleDist` (2%)

## Understanding Results

### Results Directory Structure

After optimization, you'll find:

```
optimization_results_YYYYMMDD_HHMMSS/
├── vehicle_optimization_results.json
├── traffic_light_optimization_results.json
├── combined_optimization_results.json
├── validation_results.json
├── optimized_vehicle_parameters.csv
├── traffic_lights_optimized.add.xml
├── performance_dashboard.html
├── optimization_summary_report.md
└── various visualization plots (.png files)
```

### Key Result Files

1. **`optimization_summary_report.md`**: Executive summary
2. **`performance_dashboard.html`**: Interactive dashboard
3. **`traffic_lights_optimized.add.xml`**: Optimized traffic light file
4. **`optimized_vehicle_parameters.csv`**: Parameter comparison table

## Applying Results to Your Simulation

### 1. Update Vehicle Parameters

Replace parameter values in your `routes.rou.xml`:

```xml
<vType id="rickshawDist" vClass="moped"
       accel="NEW_VALUE" decel="NEW_VALUE" sigma="NEW_VALUE"...>
```

Use values from `optimized_vehicle_parameters.csv`.

### 2. Update Traffic Lights

Replace your traffic light file with:

```bash
cp traffic_lights_optimized.add.xml traffic_lights.add.xml
```

### 3. Update Simulation Config

Use the enhanced configuration:

```bash
cp simulation_optimized.sumocfg simulation.sumocfg
```

## Advanced Usage

### Custom Optimization Bounds

Modify `config_manager.py` to adjust parameter bounds:

```python
self.vehicle_param_bounds = {
    "rickshaw": {
        "accel": (0.8, 1.5),  # Adjust these ranges
        "decel": (2.5, 4.5),
        # ...
    }
}
```

### Multi-Objective Optimization

The framework optimizes for:

1. **Primary**: Minimize travel time (40% weight)
2. **Secondary**: Minimize waiting time (30% weight)
3. **Constraint**: Maintain volume accuracy (<5% error)
4. **Constraint**: Minimize teleports (<10)

### Parallel Optimization

Run with multiple cores:

```bash
python optimization_coordinator.py --mode combined --jobs 4
```

### Custom Validation Data

Update `config_manager.py` with your own observed volumes:

```python
self.validation_data = ValidationData(
    observed_volumes={
        "south_to_north": YOUR_VALUE,
        "north_to_south": YOUR_VALUE,
        # ...
    }
)
```

## Results Analysis

### Analyze Results Post-Optimization

```bash
python results_analyzer.py optimization_results_YYYYMMDD_HHMMSS/
```

This generates:

- Parameter sensitivity analysis
- Behavior change analysis
- Performance comparison dashboard
- SUMO-ready configuration files

### Key Metrics to Monitor

1. **Volume Accuracy**: Should be <5% error
2. **Travel Time**: Target 15-25% improvement
3. **Waiting Time**: Target 20-30% improvement
4. **Throughput**: Target 8-15% improvement
5. **Simulation Stability**: <10 teleports

## Bangladesh-Specific Considerations

### Traffic Characteristics Modeled

- **High motorcycle/rickshaw proportion** (46% combined)
- **Aggressive lane-changing behavior**
- **Mixed traffic with varying speeds**
- **High density conditions**
- **Frequent bus stops**

### Validation Against Real Data

- Uses your observed traffic counts
- Incorporates calibration factors
- Maintains realistic flow patterns
- Preserves Bangladesh traffic behavior

## Troubleshooting

### Common Issues

**1. High teleport numbers**:

```bash
# Increase time-to-teleport in simulation config
<time-to-teleport value="600"/>
```

**2. Volume constraint violations**:

```bash
# Relax volume constraint in config_manager.py
target_error_threshold: float = 0.08  # Allow 8% error
```

**3. Slow optimization**:

```bash
# Reduce trial numbers
python optimization_coordinator.py --vehicle-trials 50 --tl-trials 25
```

**4. Memory issues with large networks**:

```bash
# Use smaller simulation time
self.simulation_time = 1800  # 30 minutes
```

### Validation Checks

Run these checks before optimization:

```bash
# Test baseline simulation
sumo -c simulation_optimized.sumocfg --duration-log.statistics

# Check TraCI connection
python -c "import traci; print('TraCI working')"

# Verify file paths
ls -la network.net.xml busBay.add.xml traffic_lights.add.xml
```

## Performance Expectations

### Optimization Time

- **Vehicle optimization (100 trials)**: 2-4 hours
- **Traffic light optimization (50 trials)**: 1-2 hours
- **Combined optimization (3 iterations)**: 6-12 hours

### Expected Improvements

Based on similar optimizations:

- **Travel time**: 15-25% reduction
- **Waiting time**: 20-30% reduction
- **Volume accuracy**: 5-10% improvement
- **Throughput**: 8-15% increase

## Citation and References

If using this framework for research:

```
Bangladesh Traffic Optimization Framework
Based on SUMO simulation with real-world validation data
Incorporates aggressive traffic behavior characteristics
Uses Optuna for multi-objective parameter optimization
```

## Support and Contribution

### Getting Help

1. Check the troubleshooting section
2. Review generated log files in results directory
3. Examine `optimization.log` for detailed execution logs

### Contributing

- Fork and submit pull requests
- Report issues with specific error messages
- Suggest improvements for Bangladesh traffic modeling

## License

This framework is provided for research and educational purposes. Ensure compliance with SUMO licensing terms.

---

**Note**: This framework is specifically calibrated for Bangladesh traffic conditions using your validation data. Results may need adjustment for other traffic environments.
