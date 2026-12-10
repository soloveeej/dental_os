import sys, pydicom
d = pydicom.dcmread(sys.argv[1])
print("name", d.PatientName, "id", d.PatientID, "PIR", d.PatientIdentityRemoved, "RVF", d.RecognizableVisualFeatures)
print("method", d.DeidentificationMethod)
print("study date present", "StudyDate" in d, "birth date present", "PatientBirthDate" in d)
print("remains (partial):", "DeviceUID" in d, "DateOfLastCalibration" in d)
