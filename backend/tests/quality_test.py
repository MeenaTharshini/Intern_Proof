from app.quality_analysis import analyze_python_complexity

code = """
def simple_function(x):
    return x + 10

def check_number(n):
    if n > 0:
        if n % 2 == 0:
            return "Positive even"
        else:
            return "Positive odd"
    else:
        return "Negative"
def moderate_function(n):
    if n > 0:
        print("Positive")

    if n % 2 == 0:
        print("Even")

    if n > 100:
        print("Large")

    if n < 10:
        print("Small")

    if n == 50:
        print("Fifty")


def high_complexity_function(n):
    if n > 0:
        if n > 10:
            if n > 20:
                if n > 30:
                    if n > 40:
                        return "Very high"
    return "Normal"
"""

result = analyze_python_complexity(code)

for function in result["functions"]:
    print(function)