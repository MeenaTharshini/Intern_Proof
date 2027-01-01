from app.quality_analysis import analyze_maintainability

code = """
def simple_function(a, b):
    return a + b

def complex_function(a, b, c, d, e, f):
    result = a
    result += b
    result += c
    result += d
    result += e
    result += f
    return result
class StudentManager:

    def add_student(self, name):
        pass

    def remove_student(self, student_id):
        pass

    def update_student(self, student_id, name):
        pass
"""

result = analyze_maintainability(code)

print(result)