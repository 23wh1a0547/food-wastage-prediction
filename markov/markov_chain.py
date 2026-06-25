import numpy as np

states = ["Low","Medium","High"]

transition_matrix = [
[0.6,0.3,0.1],
[0.2,0.5,0.3],
[0.1,0.3,0.6]
]

def predict_next_state(current_state):

    index = states.index(current_state)

    probabilities = transition_matrix[index]

    next_state = np.random.choice(states,p=probabilities)

    return next_state