# Food Waste Prediction

A web-based application for predicting and managing food waste using machine learning models. This project helps organizations and individuals monitor food consumption patterns, forecast waste, and receive alerts to minimize food waste.

## Features

- **Dashboard**: Interactive dashboard with data visualization and insights
- **Data Upload**: Upload CSV files containing food preparation and consumption data
- **Waste Prediction**: Predict future food waste using linear regression and Markov chain models
- **Alerts System**: Automated alerts for high waste levels
- **Email Notifications**: Send alerts via email to stakeholders
- **User Authentication**: Login system for secure access
- **NGO Integration**: Features for NGO coordination and response management
- **Data Visualization**: Charts and graphs for trend analysis and forecasting

## Technologies Used

- **Backend**: Flask (Python web framework)
- **Machine Learning**: Scikit-learn (Linear Regression), Custom Markov Chain
- **Data Processing**: Pandas, NumPy
- **Visualization**: Matplotlib
- **Database**: SQLite
- **Frontend**: HTML, CSS, Bootstrap (via templates)

## Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/Nikhitha003/food-waste-prediction.git
   cd food-waste-prediction
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Train the model** (optional, pre-trained model included):
   ```bash
   python train_model.py
   ```

4. **Run the application**:
   ```bash
   python app.py
   ```

5. **Access the app**:
   Open your browser and go to `http://localhost:5000`

## Usage

1. **Register/Login**: Create an account or login to access the dashboard
2. **Upload Data**: Upload your food waste dataset (CSV format)
3. **View Dashboard**: Analyze trends, forecasts, and receive alerts
4. **Manage Alerts**: Configure email alerts for waste thresholds
5. **NGO Features**: Access NGO dashboard for coordination

## Data Format

The application expects CSV files with columns for:
- Food prepared quantity
- Food consumed quantity
- Date/timestamp
- Other relevant metrics

Example data structure:
```
date,food_prepared,food_consumed,location
2024-01-01,100,80,Kitchen A
2024-01-02,120,90,Kitchen B
```

## Project Structure

```
food-waste-prediction/
├── app.py                 # Main Flask application
├── train_model.py         # Model training script
├── email_alert.py         # Email notification system
├── requirements.txt       # Python dependencies
├── data/
│   └── food_data.csv      # Sample dataset
├── models/
│   └── waste_model.pkl    # Trained ML model
├── markov/
│   └── markov_chain.py    # Markov chain implementation
├── static/
│   ├── style.css          # CSS styles
│   └── uploads/           # Uploaded files storage
├── templates/             # HTML templates
│   ├── index.html
│   ├── dashboard.html
│   ├── login.html
│   └── ...
└── uploads/               # Additional uploads
```

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Contact

For questions or support, please open an issue on GitHub.