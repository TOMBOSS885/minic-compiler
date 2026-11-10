value = 10
enabled = 1
Cjmp (enabled, L0, L1)
Label L0
$scope1:value = 5
print $scope1:value
Label L1
print value
