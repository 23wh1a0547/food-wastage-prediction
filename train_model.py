import pandas as pd
from sklearn.linear_model import LinearRegression
import pickle

data = pd.read_csv("data/food_data.csv")

data["waste"] = data["food_prepared"] - data["food_consumed"]

X = data[["food_prepared","food_consumed"]]
y = data["waste"]

model = LinearRegression()
model.fit(X,y)

pickle.dump(model,open("models/waste_model.pkl","wb"))

print("AI Model trained successfully")